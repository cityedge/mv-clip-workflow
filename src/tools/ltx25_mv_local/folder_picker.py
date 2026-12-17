"""Run the native directory dialog on its own UI thread/process."""
import sys
from pathlib import Path


def choose(initial, title):
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    try:
        root.attributes('-topmost', True)
        selection = filedialog.askdirectory(parent=root, initialdir=initial, title=title, mustexist=True)
        return str(Path(selection)) if selection else ''
    finally:
        root.destroy()


if __name__ == '__main__':
    print(choose(*sys.argv[1:]))
