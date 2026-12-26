"""Write the MISSION input for the plane spike. It has no credential, or the decoy credential of LAB_PLANE_DECOY."""

import argparse
import json
import os
import re
import tomllib
from pathlib import Path

from lab_plane.profile import deployment_entries
from lab_plane.quotas import read_limits


def pinned_ref(path, name):
    pattern = rf"runtime\.local/{name}@sha256:[0-9a-f]{{64}}"
    matches = [ref for ref in path.read_text().split() if re.fullmatch(pattern, ref)]
    if len(matches) != 1:
        raise ValueError(f"{path} must contain one pinned runtime.local/{name} image")
    return matches[0]


def plane_input(refs, app_refs):
    for name in ("control", "runner"):  # the kernel built the image cleanup only while it had the S3 store
        pinned_ref(refs, name)
    image = pinned_ref(app_refs, "lab-step")
    config, decoy = {"model": "stub", "plane": {"image": image}}, os.environ.get("LAB_PLANE_DECOY")
    if decoy:  # C3 inside view: the gateway of the plane holds a decoy credential. A stub trial never calls the gateway.
        config = {"model": "openrouter/decoy/model", "calls": 1, "tokens": 8192, "plane": {
            "image": image, "organizations": ["org-a"], "gateway": {
                "id": "decoy", "revision": "r1", "input_micros": 1, "output_micros": 1, "model_revision": "r1", "provider": "decoy"}}}
    if "LAB_PLANE_LIMITS" in os.environ:
        path = os.environ["LAB_PLANE_LIMITS"]  # The file can be an old plane binding, so the new image has precedence.
        config["plane"] = {**tomllib.loads(Path(path).read_text()), "artifact_limits": read_limits(path), **config["plane"]}
    entries = deployment_entries(config)
    for gateway in entries["gateways"]:
        gateway["OpenRouter"]["Credential"] = decoy
    return {
        **entries,
        "egress": [],
        "hosts": [],
        "quota": {
            # The requests keep the pods on the node. A pool can set a CPU limit above them, at most 4 CPUs for each pod.
            "pods": "450", "requests.cpu": "23", "limits.cpu": "1800",
            "requests.memory": "29Gi", "limits.memory": "29Gi",
        },
        "physical": {
            scope + kind: count
            for scope in ("Global", "Pool", "Tenant", "Run")
            for kind, count in (("Active", 450), ("Pending", 900))
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refs", type=Path, required=True)
    parser.add_argument("--app-refs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        mission = plane_input(args.refs, args.app_refs)
        args.out.write_text(json.dumps(mission, indent=2) + "\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")


if __name__ == "__main__":
    main()
