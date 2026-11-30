"""Windows launch integration, local diagnostics and single-instance activation."""
import hashlib
import logging
from logging.handlers import RotatingFileHandler
import sys
from core.preferences import data_dir


def configure_logging():
    folder=data_dir()/'logs'
    folder.mkdir(parents=True,exist_ok=True)
    handler=RotatingFileHandler(folder/'grammai.log',maxBytes=512*1024,backupCount=2,encoding='utf8')
    logging.basicConfig(level=logging.WARNING,handlers=[handler],format='%(asctime)s %(levelname)s %(message)s')
    def crash(kind,value,traceback):
        logging.critical('Unhandled exception',exc_info=(kind,value,traceback))
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.critical(None,'GrammAI encountered an error','Please restart GrammAI. Diagnostic logs: '+str(folder))
    sys.excepthook=crash


class SingleInstance:
    def __init__(self):
        from PySide6.QtNetwork import QLocalServer
        self.server=QLocalServer()
        self.name='GrammAI-'+hashlib.sha256(str(data_dir().resolve()).encode()).hexdigest()[:20]

    def acquire(self,action='activate'):
        from PySide6.QtNetwork import QLocalSocket,QLocalServer
        socket=QLocalSocket()
        socket.connectToServer(self.name)
        if socket.waitForConnected(500):
            from PySide6.QtCore import QEventLoop,QTimer
            socket.write(b'practice' if action=='practice' else b'activate');socket.flush()
            # Let the receiving window read before this short-lived launcher exits.
            loop=QEventLoop();timeout=QTimer();timeout.setSingleShot(True);timeout.timeout.connect(loop.quit)
            socket.disconnected.connect(loop.quit);timeout.start(3000)
            if socket.state()!=QLocalSocket.LocalSocketState.UnconnectedState:loop.exec()
            timeout.stop();socket.close()
            return False
        if not self.server.listen(self.name):
            QLocalServer.removeServer(self.name)
            if not self.server.listen(self.name):
                raise RuntimeError('Cannot start the GrammAI instance listener')
        return True

    def on_activate(self,callback,practice_callback=None):
        from PySide6.QtCore import QTimer
        def connection():
            while self.server.hasPendingConnections():
                socket=self.server.nextPendingConnection();done=[False]
                def dispatch(force=False,socket=socket,done=done):
                    if done[0] or (not force and socket.bytesAvailable()<8):return
                    done[0]=True;action=bytes(socket.read(64))
                    socket.disconnectFromServer();socket.deleteLater()
                    (practice_callback if action==b'practice' and practice_callback else callback)()
                socket.readyRead.connect(dispatch)
                socket.disconnected.connect(lambda dispatch=dispatch:dispatch(True))
                if socket.bytesAvailable():dispatch()
                else:QTimer.singleShot(500,lambda dispatch=dispatch:dispatch(True))
        self.server.newConnection.connect(connection)
