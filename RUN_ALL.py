import subprocess
import time
import os
import sys
import psutil

# Automatically detect PROJECT folder (portable across devices)
base_dir = os.path.dirname(os.path.abspath(__file__))


def is_script_running(script_name):
    """Checks if a python script with a specific name is already running."""
    for proc in psutil.process_iter(['cmdline']):
        try:
            cmdline = proc.info['cmdline']
            if cmdline and any(script_name in s for s in cmdline):
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return False


def kill_existing_script(script_name):
    """Force closes any existing instances of the script."""
    for proc in psutil.process_iter(['cmdline']):
        try:
            cmdline = proc.info['cmdline']
            if cmdline and any(script_name in s for s in cmdline):
                proc.kill()
                print(f"🛑 Closed existing instance of {script_name}")
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue


def run_background_small(script_name, force_restart=False):
    """
    Launches listener in a MINIMIZED, small-footprint window.
    """
    script_path = os.path.join(base_dir, script_name)

    if force_restart:
        kill_existing_script(script_name)

    if is_script_running(script_name):
        print(f"✅ {script_name} is already active in background.")
        return

    print(f"🚀 Starting {script_name} (Minimized)...")

    # --- PORTABILITY FIX (added) -----------------------------------------
    # The original "start ... cmd.exe /min" command only works on Windows.
    # On any other device (Mac/Linux), os.name != 'nt', so we now fall back
    # to a plain background process instead of crashing. The Windows path
    # below is completely unchanged.
    if os.name == "nt":
        cmd = (
            f'start "{script_name}" /min cmd.exe /k "'
            f'mode con: cols=60 lines=15 && '
            f'title {script_name} && '
            f'python \"{script_path}\""'
        )
        subprocess.Popen(cmd, shell=True)
    else:
        subprocess.Popen([sys.executable, script_path])
    # -----------------------------------------------------------------------


def run_script(script_name):
    """Standard sequential run (Waits for finish)"""
    script_path = os.path.join(base_dir, script_name)
    if not os.path.exists(script_path):
        print(f"❌ Error: {script_name} not found!")
        return
    print(f"\n>>> STARTING: {script_name}...")
    subprocess.run([sys.executable, script_path])
    print(f">>> FINISHED: {script_name}")



def main():
    print("=" * 50)
    print("      STOCK SYSTEM MASTER CONTROLLER      ")
    print("=" * 50)

    # 1. Update Market Data
    run_script("Data_collector.py")

    # 2. Update Sentiment Scores (ADDED - FINAL YEAR PROJ.py requires
    #    sentiment/SentiScore.xlsx to already exist, but the original
    #    controller never ran this step, so it was missing here.)
    run_script("sentiment.py")

    # 3. Generate Security Keys
    run_script("generate_keys.py")

    # 4. Background listeners
    run_background_small("auto_encrypt.py", force_restart=False)
    run_background_small("auto_decrypt.py", force_restart=False)

    print(">>> Finalizing background services...")
    time.sleep(3)

    # 5. Main Prediction Engine (now also runs the 6 blockchain feature
    #    modules internally - see blockchain_modules/)
    run_script("FINAL YEAR PROJ.py")

    print("\n" + "=" * 50)
    print("      ALL PROCESSES COMPLETED      ")
    print("=" * 50)

    # ✅ FINAL CLEAN SHUTDOWN (ONLY AFTER ENTER)
    kill_existing_script("auto_encrypt.py")
    kill_existing_script("auto_decrypt.py")

    # 6. Optional: benchmark against ARIMA / LSTM / Bi-LSTM (ADDED)
    run_compare = input("\nRun ARIMA / LSTM / Bi-LSTM comparison now? (y/N): ").strip().lower()
    if run_compare == "y":
        run_script(os.path.join("comparison_models", "run_comparison.py"))

    input("Press Enter to exit controller...")


if __name__ == "__main__":
    main()
