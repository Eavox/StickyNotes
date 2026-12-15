"""Double-click launcher (Windows) and PyInstaller entry point."""
import multiprocessing

from stickynotes.app import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
