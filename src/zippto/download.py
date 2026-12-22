"""Download the dataset, verify its checksum, and extract it to data/raw."""
import hashlib
import io
import urllib.request
import zipfile
from pathlib import Path

URL = "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip"
SHA256 = "51695f151f550dbf3268389acac242c2fae7973002977125c353b34df342946e"
RAW = Path(__file__).resolve().parents[2] / "data" / "raw"


def main() -> None:
    with urllib.request.urlopen(URL, timeout=120) as response:
        payload = response.read()
    if hashlib.sha256(payload).hexdigest() != SHA256:
        raise SystemExit("Checksum mismatch: the dataset has changed, refusing to continue.")
    RAW.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        archive.extractall(RAW)
    print(f"Dataset verified and extracted to {RAW}")


if __name__ == "__main__":
    main()
