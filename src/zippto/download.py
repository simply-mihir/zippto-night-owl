"""Read the supplied archive, verify its checksum, and extract it to data/raw."""
import hashlib
import io
import sys
import zipfile
from pathlib import Path

SHA256 = "51695f151f550dbf3268389acac242c2fae7973002977125c353b34df342946e"
RAW = Path(__file__).resolve().parents[2] / "data" / "raw"


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Provide the path to the challenge ZIP from the brief.")
    payload = Path(sys.argv[1]).read_bytes()
    if hashlib.sha256(payload).hexdigest() != SHA256:
        raise SystemExit("Checksum mismatch: the dataset has changed, refusing to continue.")
    RAW.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        archive.extractall(RAW)
    print(f"Dataset verified and extracted to {RAW}")


if __name__ == "__main__":
    main()
