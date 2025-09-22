import os
import sys

def fix_file(path):
    with open(path, "rb") as f:
        data = f.read()
    for enc in ("utf-8", "utf-16", "utf-16-le", "utf-16-be", "latin-1"):
        try:
            text = data.decode(enc)
            break
        except Exception:
            text = None
    if text is None:
        print(f"Could not decode {path!r}", file=sys.stderr)
        return False
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"Re-saved {path} as UTF-8")
    return True

def walk_and_fix(root):
    cnt = 0
    for dirpath, _, files in os.walk(root):
        for fn in files:
            if fn.lower().endswith((".html",".htm",".jinja",".txt",".js",".css")):
                if fix_file(os.path.join(dirpath, fn)):
                    cnt += 1
    return cnt

if __name__ == "__main__":
    root = sys.argv[1] if len(sys.argv) > 1 else "templates"
    fixed = walk_and_fix(root)
    print(f"Fixed {fixed} files under {root}")
