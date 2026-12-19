"""Build an allowlisted, deterministic IPM source-stage archive. No install or publish."""
import argparse, gzip, hashlib, io, json, pathlib, re, subprocess, tarfile, zipfile
ROOT = pathlib.Path(__file__).resolve().parent
REV = "HEAD"  # Default to the current committed source; use --revision for a reviewed exact SHA.
PATHS = ["analytics/consumer.py","analytics/supplier_reference.py","analytics/streamlit_app.py","analytics/supplier-kpi.json","analytics/requirements-streamlit-windows-py314.txt","analytics/qualification/supplier-probe-result.json","analytics/test_consumer.py","analytics/test_supplier_reference.py","ingestion/README.md","ingestion/E1-QUICKSTART.md","ingestion/contracts.json","ingestion/live.py","ingestion/portable.py","ingestion/test_live.py","ingestion/test_portable.py","ingestion/test_transport.py","research/sco-capability-census/dataset-manifest.json","research/sco-capability-census/E1_04_MODEL_CONTRACTS.json","northstar/site","northstar/contracts","evolution","analytics/check_canonical.py","analytics/local_analytics.py","analytics/native_report.py","analytics/operations.py","analytics/reports.py","analytics/test_bi_transport.py","analytics/test_check_canonical.py","analytics/test_local_analytics.py","analytics/test_operations.py","analytics/test_reports.py","analytics/test_streamlit_session.py","analytics/powerbi","analytics/tableau","analytics/warehouse-dashboard","analytics/qualification/check_operations_browser.py","analytics/qualification/check_streamlit_apptest.py","northstar/tests/check_supplier_selection.mjs"]
# Allowlisted paths that the public northstar-sco subset intentionally leaves out. Any other missing path fails the build.
PUBLIC_OMISSIONS = {"analytics/streamlit_app.py","analytics/requirements-streamlit-windows-py314.txt","analytics/qualification/supplier-probe-result.json","evolution","analytics/test_streamlit_session.py","analytics/tableau","analytics/qualification/check_operations_browser.py","analytics/qualification/check_streamlit_apptest.py","northstar/tests/check_supplier_selection.mjs"}
def build(repo, out, revision=REV):
    out = pathlib.Path(out).resolve()
    if out.exists():
        raise FileExistsError(str(out))
    if revision != "HEAD" and not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("revision must be HEAD or an exact 40-digit commit SHA")
    actual = subprocess.check_output(["git","-C",str(repo),"rev-parse","--verify",revision+"^{commit}"],text=True).strip()
    if revision != "HEAD" and actual != revision:
        raise ValueError("source revision mismatch")
    # The public northstar-sco repository is a subset of the team repository: archive only allowlisted paths present at this revision.
    tracked = subprocess.check_output(["git","-C",str(repo),"ls-tree","-r","--name-only",actual],text=True).splitlines()
    paths = [a for a in PATHS if any(t==a or t.startswith(a+"/") for t in tracked)]
    omitted = [a for a in PATHS if a not in paths]
    missing = [a for a in omitted if a not in PUBLIC_OMISSIONS]
    if missing:
        raise FileNotFoundError("required allowlisted paths missing: "+", ".join(missing))
    blob = subprocess.check_output(["git","-C",str(repo),"archive","--format=zip",actual,"--",*paths])
    files = {}
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        for entry in z.infolist():
            if entry.is_dir():
                continue
            p = pathlib.PurePosixPath(entry.filename)
            if p.is_absolute() or ".." in p.parts or not any(str(p)==a or str(p).startswith(a+"/") for a in paths):
                raise ValueError("unexpected archive path: "+str(p))
            if (entry.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError("symlink in source archive")
            files["payload/"+str(p)] = z.read(entry)
    for a in paths:
        if not any(p=="payload/"+a or p.startswith("payload/"+a+"/") for p in files):
            raise ValueError("missing source path: "+a)
    files["module.xml"]=(ROOT/"module.xml").read_bytes()
    files["payload/INSTALL.md"]=(ROOT/"INSTALL.md").read_bytes()
    manifest={"source_commit":actual,"omitted_paths":omitted,"files":{p:{"bytes":len(v),"sha256":hashlib.sha256(v).hexdigest()} for p,v in sorted(files.items())}}
    files["payload/PACKAGE-MANIFEST.json"]=(json.dumps(manifest,sort_keys=True,indent=2)+"\n").encode()
    stage=out/"stage"
    stage.mkdir(parents=True)
    for p,v in sorted(files.items()):
        dst=stage/p
        dst.parent.mkdir(parents=True,exist_ok=True)
        dst.write_bytes(v)
    archive=out/"holiday-rush-northstar-0.1.1-alpha.1-review-source.tgz"
    with archive.open("wb") as raw, gzip.GzipFile(filename="",mode="wb",fileobj=raw,mtime=0) as gz, tarfile.open(fileobj=gz,mode="w|",format=tarfile.PAX_FORMAT) as tar:
        for p,v in sorted(files.items()):
            info=tarfile.TarInfo(p);info.size=len(v);info.mtime=0;info.mode=0o644;info.uid=info.gid=0
            tar.addfile(info,io.BytesIO(v))
    with tarfile.open(archive,"r:gz") as tar:
        assert sorted(tar.getnames())==sorted(files)
        for p,v in files.items():
            assert tar.extractfile(p).read()==v
    print(json.dumps({"source_commit":actual,"files":len(files),"archive_bytes":archive.stat().st_size,"sha256":hashlib.sha256(archive.read_bytes()).hexdigest(),"archive":str(archive),"status":"SOURCE_STAGE_BUILD_PASS; IPM_LOAD_NOT_RUN"}))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--repo",required=True);p.add_argument("--out",required=True);p.add_argument("--revision",default=REV,help="HEAD or reviewed exact full commit SHA");a=p.parse_args();build(a.repo,a.out,a.revision)
