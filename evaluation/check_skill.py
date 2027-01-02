"""Static inspection of an exact skill ZIP; no extraction or external requests."""
import ast
import argparse, hashlib, json, re, zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

def check_helpers(z, root, errors):
    """Follow known local imports, including deferred imports, without executing."""
    modules = {"project_memory", "localization", "pm_flow"}
    pending = ["project_memory"]
    checked = []
    while pending:
        module = pending.pop()
        if module in checked:
            continue
        checked.append(module)
        filename = "scripts/" + module + ".py"
        try:
            info = z.getinfo(root + filename)
        except KeyError:
            errors.append("missing " + filename)
            continue
        if info.file_size > 1024 * 1024:
            errors.append("oversized " + filename)
            continue
        try:
            source = z.read(info).decode("utf-8-sig")
            tree = ast.parse(source, filename)
            if not tree.body:
                raise ValueError("empty module")
        except (SyntaxError, ValueError, RecursionError):
            errors.append("invalid " + filename)
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module in modules:
                pending.append(node.module)
            elif isinstance(node, ast.Import):
                pending.extend(a.name for a in node.names if a.name in modules)
    return sorted(checked)


def inspect(path):
    raw=Path(path).read_bytes()
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        if len(set(names))!=len(names): raise ValueError("duplicate ZIP entries")
        errors=[];warnings=[]
        root="project-memory-skill/"
        if any(not n.startswith(root) or PurePosixPath(n).is_absolute() or ".." in PurePosixPath(n).parts or "\\" in n or ":" in n or ((z.getinfo(n).external_attr>>16)&0o170000)==0o120000 for n in names):
            raise ValueError("unsafe member")
        if z.testzip(): raise ValueError("CRC failure")
        main=root+"SKILL.md"
        if main not in names: raise ValueError("SKILL.md missing")
        body=z.read(main).decode("utf-8")
        parts=body.split("---",2)
        if len(parts)!=3 or parts[0].strip(): raise ValueError("missing frontmatter")
        meta=parts[1];content=parts[2]
        desc=re.search(r"(?m)^description:\s*(.+)$",meta)
        name=re.search(r"(?m)^name:\s*(.+)$",meta)
        if not name or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*",name.group(1).strip()):errors.append("bad or missing name")
        if not desc or not desc.group(1).strip():errors.append("missing description")
        if desc and len(desc.group(1))>1024:warnings.append("description exceeds 1024 characters")
        if len(content.splitlines())>500:warnings.append("body exceeds 500 lines")
        refs=0; external=0
        for filename in names:
            if not filename.endswith(".md"): continue
            data=z.read(filename).decode("utf-8")
            for link in re.findall(r"(?<!!)\[[^\]\n]+\]\(([^)\n]+)\)",data):
                if link.startswith(("#","<","#")):continue
                if re.search(r"[{}<>]",link): continue
                try:u=urlsplit(link)
                except ValueError:continue
                if u.scheme or u.netloc:
                    external+=1;continue
                target=unquote(u.path)
                if not target:continue
                # Normalize archive-relative path without accessing filesystem.
                import posixpath
                resolved=posixpath.normpath(posixpath.join(posixpath.dirname(filename),target))
                refs+=1
                if resolved not in names and not any(n.startswith(resolved.rstrip("/")+"/") for n in names):
                    warnings.append("unresolved documented link: "+filename.removeprefix(root)+" -> "+target)
        helpers = check_helpers(z, root, errors)
        required=["LICENSE"]
        for f in required:
            if root+f not in names:errors.append("missing "+f)
        return {"evidence_level":"E0","required_python_modules":helpers,"zip_sha256":hashlib.sha256(raw).hexdigest(),"zip_bytes":len(raw),"file_count":sum(not x.endswith("/") for x in names),"description_characters":len(desc.group(1)) if desc else 0,"skill_body_lines":len(content.splitlines()),"relative_links_checked":refs,"external_links_not_opened":external,"errors":errors,"warnings":sorted(set(warnings)),"limitations":"Static structure, not automatically triggered, not a security proof or behavioral score."}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("skill",type=Path);a=p.parse_args()
    try:r=inspect(a.skill)
    except (ValueError,OSError,zipfile.BadZipFile) as e:p.error(str(e))
    print(json.dumps(r,ensure_ascii=False,indent=2))
    raise SystemExit(bool(r["errors"]))
if __name__=="__main__":main()
