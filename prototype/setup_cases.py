"""Provision demo credentials or rotate one role while the server is stopped."""
import argparse
from pathlib import Path
from local_keys import provision

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--rotate',choices=('jordan','maya','checker','author','reviewer'))
    args=parser.parse_args()
    folder=Path(__file__).resolve().parent/'.knowledge'
    for name in ([args.rotate] if args.rotate else ('postgres','jordan','maya','checker')):
        provision(folder,name,rotate=bool(args.rotate))
