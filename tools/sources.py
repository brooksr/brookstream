"""Collect third-party sources for the public Android release."""
import concurrent.futures
import hashlib
from pathlib import Path
import subprocess
import sys
import zipfile

root = Path(__file__).resolve().parents[1]
cache = root / "android/app/build/source-cache"
cache.mkdir(exist_ok=True, parents=True)
libraries = root / "android/app/build/release-libraries.txt"
native = root / "tools/native-sources.txt"


def collect(item):
    name, url, digest = item
    path = cache / name
    if not path.exists():
        tmp = path.with_suffix(path.suffix + ".part")
        subprocess.run(["curl", "-fsSL", "--max-time", "120", "--retry", "2",
                        "--proto", "=https", "-o", str(tmp), url], check=True)
        tmp.replace(path)
    if digest and hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Check upstream archive for changes: {name}")
    if name.endswith(".jar") and not zipfile.is_zipfile(path):
        raise ValueError(name)
    return path


def inputs():
    for line in native.read_text().splitlines():
        digest, name, url = line.split()
        yield name, url, digest
    for coord in libraries.read_text().splitlines():
        group, artifact, version = coord.split(":")
        # Common Kotlin sources ship in kotlin-stdlib (commonMain).
        if artifact == "kotlin-stdlib-common":
            continue
        if artifact.endswith("-bom") or "empty-to-avoid-conflict" in version:
            continue
        if group == "io.github.anilbeesetti":
            if f"nextlib-{version}.tar.gz" not in native.read_text():
                raise ValueError("Refresh native-sources.txt for the new NextLib version")
            continue
        repo = "https://dl.google.com/dl/android/maven2" if group.startswith("androidx.") else "https://repo.maven.apache.org/maven2"
        name = f"{artifact}-{version}-sources.jar"
        yield f"{group}-{name}", f"{repo}/{group.replace('.', '/')}/{artifact}/{version}/{name}", None


if __name__ == "__main__":
    items = list(inputs())
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        jobs = [pool.submit(collect, item) for item in items]
    for job in jobs:
        if job.exception():
            print(job.exception(), file=sys.stderr)
    with zipfile.ZipFile(sys.argv[1], "w") as archive:
        for file in [libraries, native] + [job.result() for job in jobs]:
            archive.write(file, file.name)
