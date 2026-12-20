from pathlib import Path

ROOT = Path(r"C:\Users\user\Desktop\農場物語")
SKIP_DIRS = {"build", "dist", "__pycache__", ".git", ".vscode", ".idea"}

def main():
    if not ROOT.exists():
        print(f"找不到資料夾：{ROOT}")
        return

    print(f"ROOT: {ROOT}\n")
    for p in sorted(ROOT.rglob("*")):
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        rel = p.relative_to(ROOT)
        if p.is_dir():
            print(f"[DIR]  {rel}/")
        else:
            size_kb = p.stat().st_size / 1024
            print(f"[FILE] {rel}  ({size_kb:.1f} KB)")

if __name__ == "__main__":
    main()
