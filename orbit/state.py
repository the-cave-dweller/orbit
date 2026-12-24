# SPDX-License-Identifier: GPL-3.0-only
"""Small, toolkit-neutral snapshots. No device information is written to disk."""

def blank(error=""):
    return dict(error=error, local="", devices=[], selected="", battery=-1,
                charging=False, profile="auto", caps=[], players=[], player="", title="", artist="",
                playing=False, volume=-1, muted=False, can_mute=False, volume_label="")


def device(uid, name, kind="desktop", paired=False, online=True,
           incoming=False, outgoing=False, key=""):
    return dict(id=uid, name=name, type=kind, paired=paired, online=online,
                incoming=incoming, outgoing=outgoing, key=key if incoming or outgoing else "")


def target(state):
    return next((d for d in state["devices"] if d["id"] == state["selected"]), None)
