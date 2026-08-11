"""Direct (non-gesture) system volume control via pycaw — used for voice
commands like "mute", "volume up", "volume down"."""

from pycaw.pycaw import AudioUtilities

_volume_iface = None


def get_volume_interface():
    """Shared EndpointVolume interface — also used by gesture_features.py
    for the hand-pinch volume control, so both stay in sync."""
    global _volume_iface
    if _volume_iface is None:
        device = AudioUtilities.GetSpeakers()
        _volume_iface = device.EndpointVolume
    return _volume_iface


def nudge_system_volume(step_db):
    vi = get_volume_interface()
    current = vi.GetMasterVolumeLevel()
    min_vol, max_vol = vi.GetVolumeRange()[0], vi.GetVolumeRange()[1]
    vi.SetMasterVolumeLevel(max(min_vol, min(max_vol, current + step_db)), None)


def mute_system(mute=True):
    get_volume_interface().SetMute(1 if mute else 0, None)
