"""Native Windows toast delivery and opt-in current-user startup integration."""
import base64,os,subprocess,sys
from pathlib import Path
from xml.sax.saxutils import escape
from PySide6.QtCore import QObject,Signal,QProcess,QTimer

APP_ID='GrammAI.Desktop'
PROTOCOL='grammai://practice'
RUN_KEY=r'Software\Microsoft\Windows\CurrentVersion\Run'


def launch_command(*args):
    command=[sys.executable] if getattr(sys,'frozen',False) else [sys.executable,str(Path(__file__).resolve().parents[1]/'main.py')]
    return subprocess.list2cmdline([*command,*args])


def set_startup(enabled):
    if sys.platform!='win32':
        if enabled:raise OSError('Start with Windows is available on Windows only.')
        return
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,RUN_KEY,0,winreg.KEY_SET_VALUE) as key:
        if enabled:winreg.SetValueEx(key,'GrammAI',0,winreg.REG_SZ,launch_command('--tray'))
        else:
            try:winreg.DeleteValue(key,'GrammAI')
            except FileNotFoundError:pass


def register_protocol():
    if sys.platform!='win32':raise OSError('Windows notifications are available on Windows only.')
    import winreg
    for path,values in ((r'Software\Classes\grammai',{'':'URL:GrammAI','URL Protocol':''}),
        (r'Software\Classes\grammai\shell\open\command',{'':launch_command('--activation-uri')+' "%1"'}),
        (r'Software\Classes\AppUserModelId'+'\\'+APP_ID,{'DisplayName':'GrammAI','IconUri':str(Path(sys.executable) if getattr(sys,'frozen',False) else Path(__file__).resolve().parents[1]/'ui/assets/grammai.ico')})):
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,path,0,winreg.KEY_SET_VALUE) as key:
            for name,value in values.items():winreg.SetValueEx(key,name,0,winreg.REG_SZ,value)


def toast_xml(count,test=False,remaining=None,*,combined=False):
    count=max(1,int(count));quick=min(5,count)
    title='A little practice?' if not test else 'Your practice reminder is ready'
    message=f'{count} '+('card is' if count==1 else 'cards are')+' due. Try a quick session.' if not test else 'This is a test. Click to open your saved-card practice.'
    if not test and remaining is not None:
        message=str(max(1,int(remaining)))+' more '+('card' if remaining==1 else 'cards')+' to finish today’s goal. Try a quick session.'
    if combined:
        message = 'Open Today to continue your Mandarin practice.' if not test else 'This is a test. Click to open Today.'
    action = 'Open practice' if test or combined else 'Practice '+str(quick)+' '+('card' if quick==1 else 'cards')
    return ('<toast activationType="protocol" launch="'+PROTOCOL+'"><visual><binding template="ToastGeneric">'
        '<text>'+escape(title)+'</text><text>'+escape(message)+'</text></binding></visual><actions>'
        '<action content="'+action+'" activationType="protocol" arguments="'+PROTOCOL+'"/>'
        '</actions><audio silent="true"/></toast>')


def powershell_script(count,test=False,remaining=None,*,combined=False):
    xml=base64.b64encode(toast_xml(count,test,remaining,combined=combined).encode('utf8')).decode('ascii')
    return """$ErrorActionPreference='Stop'
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime] > $null
[Windows.UI.Notifications.ToastNotifier, Windows.UI.Notifications, ContentType=WindowsRuntime] > $null
[Windows.UI.Notifications.ToastNotification, Windows.UI.Notifications, ContentType=WindowsRuntime] > $null
[Windows.UI.Notifications.NotificationSetting, Windows.UI.Notifications, ContentType=WindowsRuntime] > $null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType=WindowsRuntime] > $null
$document=New-Object Windows.Data.Xml.Dom.XmlDocument
$document.LoadXml([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('"""+xml+"""')))
$notifier=[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('GrammAI.Desktop')
$setting=$notifier.Setting
if ($null -ne $setting -and $setting.ToString() -ne 'Enabled') { Write-Output ('BLOCKED:'+ $setting.ToString()); exit 2 }
$toast=[Windows.UI.Notifications.ToastNotification]::new($document)
$toast.Tag='"""+('test' if test else 'daily')+"""'
$toast.Group='practice'
$toast.ExpirationTime=[DateTimeOffset]::Now.AddHours(2)
$notifier.Show($toast)
Write-Output 'SENT'
"""


class WindowsNotifications(QObject):
    completed=Signal(bool,str)
    def __init__(self,parent=None):
        super().__init__(parent);self.process=None
        self.timeout=QTimer(self);self.timeout.setSingleShot(True);self.timeout.setInterval(20000);self.timeout.timeout.connect(self._timeout)
    def send(self,count,test=False,remaining=None,*,combined=False):
        if self.process:return False
        try:register_protocol()
        except OSError as exc:self.completed.emit(False,str(exc));return False
        self.process=QProcess(self);self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.finished.connect(self._finished);self.process.errorOccurred.connect(self._failed)
        script=base64.b64encode(powershell_script(count,test,remaining,combined=combined).encode('utf-16-le')).decode('ascii')
        exe=str(Path(os.environ.get('SystemRoot','C:/Windows'))/'System32/WindowsPowerShell/v1.0/powershell.exe')
        self.process.start(exe,['-NoLogo','-NoProfile','-NonInteractive','-WindowStyle','Hidden','-EncodedCommand',script]);self.timeout.start();return True
    def _finished(self,code,*args):
        if not self.process:return
        output=bytes(self.process.readAllStandardOutput()).decode('utf8',errors='replace')
        success=code==0 and 'SENT' in output
        message='Sent to Windows. Do Not Disturb may hide the banner; check Notification Center.' if success else ('Windows notifications are disabled for GrammAI. Enable them in Windows Settings → System → Notifications.' if 'BLOCKED:' in output else 'Windows could not send the reminder. Check Windows notification settings and try again.')
        self._complete(success,message)
    def _failed(self,error):
        if self.process and error==QProcess.ProcessError.FailedToStart:self._complete(False,'Could not start Windows notification delivery.')
    def _timeout(self):
        if self.process:self.process.kill();self._complete(False,'Windows notification delivery timed out. Try again.')
    def _complete(self,ok,message):
        self.timeout.stop();process=self.process;self.process=None
        if process:process.deleteLater()
        self.completed.emit(ok,message)
    def close(self):
        self.timeout.stop()
        if self.process:
            self.process.kill();self.process.waitForFinished(1000)
            if self.process:self.process.deleteLater();self.process=None
