"""Render actual reviewed build artifact details into GitHub Actions job summary."""
import hashlib, os
from pathlib import Path
def main():
    paths=list(Path("dist").glob("Project_Memory_Skill_v*.zip"))
    if len(paths)!=1:raise SystemExit("Expected one installable ZIP")
    p=paths[0]; data=p.read_bytes(); sha=hashlib.sha256(data).hexdigest()
    if p.with_name(p.name+".sha256").read_text(encoding="ascii").strip()!=f"{sha}  {p.name}":
        raise SystemExit("Checksum sidecar mismatch")
    url=os.environ.get("ARTIFACT_URL","")
    if url and not url.startswith("https://github.com/"):raise SystemExit("Unexpected artifact URL")
    text=f"""## 安装包 / Installable skill ZIP
- 文件 / File: `{p.name}`
- 大小 / Bytes: {len(data):,}
- SHA-256: `{sha}`
- 解压 Actions 下载的外层容器，只将上面列出的内层 ZIP 附加到 Release。
- Unpack the outer Actions artifact; upload only the inner ZIP above to Release.
- 工作流不会自动发布。 / Publication remains manual.
"""
    if url:text+="\n[下载构建产物 / Download artifact]("+url+")\n"
    with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as out:out.write(text)
if __name__=="__main__":main()
