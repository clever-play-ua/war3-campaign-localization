"""screenshots of the concepts with headless Edge (no window on the screen): python shoot.py [v01 v02 ...]"""
import os, subprocess, sys, tempfile
H = os.path.dirname(os.path.abspath(__file__))
EDGE = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
OUT = os.path.join(H, 'znimky')
os.makedirs(OUT, exist_ok=True)
names = sys.argv[1:] or [f'v{i:02d}' for i in range(1, 21)] + ['v07#menu']
prof = tempfile.mkdtemp(prefix='edge_shot_')
for n in names:
    page, _, hash_ = n.partition('#')   # v07#menu = v07.html with the mission list open -> v07_menu.png
    png = os.path.join(OUT, n.replace('#', '_') + '.png')
    if os.path.exists(png):
        os.remove(png)
    subprocess.run([EDGE, '--headless=new', '--disable-gpu', '--hide-scrollbars', '--force-device-scale-factor=1',
                    f'--user-data-dir={prof}', '--window-size=1440,900', '--virtual-time-budget=1500',
                    f'--screenshot={png}', 'file:///' + os.path.join(H, page + '.html').replace('\\', '/') + ('#' + hash_ if hash_ else '')],
                   capture_output=True, timeout=60)
    print(n, 'OK' if os.path.exists(png) else 'FAILED')
