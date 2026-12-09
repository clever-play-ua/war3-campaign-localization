"""screenshots of the mockups with headless Edge: python shoot.py [v01 v02 ...]"""
import os, subprocess, sys, tempfile
H = os.path.dirname(os.path.abspath(__file__))
EDGE = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
OUT = os.path.join(H, 'znimky')
os.makedirs(OUT, exist_ok=True)
names = sys.argv[1:] or [f'v{i:02d}' for i in range(1, 21)]
prof = tempfile.mkdtemp(prefix='edge_shot_')
for n in names:
    png = os.path.join(OUT, n + '.png')
    if os.path.exists(png):
        os.remove(png)
    subprocess.run([EDGE, '--headless=new', '--disable-gpu', '--hide-scrollbars', '--force-device-scale-factor=1',
                    f'--user-data-dir={prof}', '--window-size=1440,900', '--virtual-time-budget=2000',
                    f'--screenshot={png}', 'file:///' + os.path.join(H, n + '.html').replace('\\', '/')],
                   capture_output=True, timeout=60)
    print(n, 'OK' if os.path.exists(png) else 'FAILED')
