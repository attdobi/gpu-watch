import sys,plistlib,os,subprocess
from pathlib import Path
root=Path(__file__).resolve().parent
label='local.blackwell.gpuwatch'
domain='gui/'+str(os.getuid())
file=Path.home()/'Library'/'LaunchAgents'/(label+'.plist')
mode=sys.argv[1] if len(sys.argv)>1 else 'daily'
if mode not in ('daily','fast','stop'): raise SystemExit('Choose daily, fast or stop')
job=dict(Label=label,ProgramArguments=[sys.executable,str(root/'watch.py')],RunAtLoad=True,
         StandardOutPath=str(root/'watch.log'),StandardErrorPath=str(root/'errors.log'))
if mode=='fast': job['StartInterval']=900
else: job['StartCalendarInterval']=dict(Hour=8,Minute=0)
if sys.platform!='darwin': raise SystemExit('Requires macOS')
file.parent.mkdir(exist_ok=True,parents=True)
if file.exists():
    subprocess.run(['launchctl','bootout',domain,str(file)],check=False)
    file.unlink()
if mode!='stop':
    file.write_bytes(plistlib.dumps(job))
    subprocess.run(['launchctl','bootstrap',domain,str(file)],check=True)
print('GPU Watch:',mode)
