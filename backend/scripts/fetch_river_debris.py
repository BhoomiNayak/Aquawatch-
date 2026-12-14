"""Download and verify version 2 of the floating waste and river vegetation dataset."""
import hashlib
from pathlib import Path
from zipfile import ZipFile

import requests

ROOT = Path(__file__).resolve().parents[1] / 'datasets/river_debris_v2'
FILES = 'https://data.mendeley.com/public-api/datasets/j26w4m645z/files?folder_id=root&version=2'


def main():
    ROOT.mkdir(exist_ok=True,parents=True)
    listing = requests.get(FILES, timeout=30)
    listing.raise_for_status()
    info, = listing.json()
    details = info['content_details']
    archive = ROOT/'source.zip'
    if not archive.exists():
        part = archive.with_suffix('.part')
        with requests.get(details['download_url'],stream=True,timeout=90) as response, part.open('wb') as out:
            response.raise_for_status()
            for chunk in response.iter_content(1<<20):
                out.write(chunk)
        with part.open('rb') as data:
            if hashlib.file_digest(data,'sha256').hexdigest()!=details['sha256_hash']:
                raise ValueError('Dataset checksum mismatch')
        part.replace(archive)
    with archive.open('rb') as data:
        if hashlib.file_digest(data,'sha256').hexdigest()!=details['sha256_hash']:
            raise ValueError('Existing archive checksum mismatch')
    with ZipFile(archive) as dataset:
        if any(not (ROOT/path).resolve().is_relative_to(ROOT) for path in dataset.namelist()):
            raise ValueError('Invalid dataset member path')
        dataset.extractall(ROOT)


if __name__=='__main__':
    main()
