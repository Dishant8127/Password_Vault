
import PyInstaller.__main__
import sys
import os
import shutil

import time
import errno
import stat

def handle_remove_readonly(func, path, exc):
    excvalue = exc[1]
    if func in (os.rmdir, os.remove, os.unlink) and excvalue.errno == errno.EACCES:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    else:
        raise

def force_cleanup(path, retries=5, sleep=1.0):
    if not os.path.exists(path):
        return
        
    for i in range(retries):
        try:
            shutil.rmtree(path, ignore_errors=False, onerror=handle_remove_readonly)
            print(f"✅ Cleaned up {path}")
            return
        except Exception as e:
            print(f"⚠️ Cleanup failed for {path} (Attempt {i+1}/{retries}): {e}")
            time.sleep(sleep)
            
    print(f"❌ Could not clean up {path}. Please close any files in this folder manually.")
    sys.exit(1)

# Clean previous builds
force_cleanup('build')
force_cleanup('dist')

# Assets path
# Initial separator for Windows is ;
add_data_sep = ';' if os.name == 'nt' else ':'
add_data = f"assets{add_data_sep}assets"

# print("Building PasswordVault...")

print("🚀 Building PasswordVault (PRO build with splash)...")



# ------------------ PyInstaller Build ------------------
PyInstaller.__main__.run([
    "main.py",
    "--name=Password_Vault",

    # 🔥 IMPORTANT: onedir for speed
    "--onedir",

    # GUI app (no console)
    "--noconsole",                 

    # Assets & icon
    f"--add-data={add_data}",
    "--icon=assets/app_icon.ico",
        "--version-file=version_info.txt",

    # Clean build
    "--clean",
    "--noconfirm",

    # Tkinter / PIL fixes - standard hooks are sufficient usually
    "--hidden-import=PIL._tkinter_finder",
    # "--collect-all=gui",     <-- REDUNDANT & SLOW
    # "--collect-all=tkinter", <-- REDUNDANT & SLOW
    # "--collect-all=PIL",     <-- REDUNDANT & SLOW
    
    # Ensure root path is included
    "--paths=.",
])

# Copy the extension folder to the dist directory
dist_ext_path = os.path.join('dist', 'Password_Vault', 'extension')
if os.path.exists('extension'):
    if os.path.exists(dist_ext_path):
        shutil.rmtree(dist_ext_path, ignore_errors=True)
    shutil.copytree('extension', dist_ext_path)
    print("✅ Extension folder copied to dist/Password_Vault/extension")

print("✅ Build complete!")
print("📁 Check: dist/PasswordVault/PasswordVault.exe")
