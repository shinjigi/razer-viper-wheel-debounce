"""Query a Razer mouse over its vendor HID feature report (openrazer protocol, 90-byte report)."""
import sys
import time
import hid

VID = 0x1532
PIDS = {0x00A5: "Viper V2 Pro (wired)", 0x00A6: "Viper V2 Pro (wireless dongle)"}

COMMANDS = {
    "firmware": (0x00, 0x81, 0x02),
    "serial": (0x00, 0x82, 0x16),
    "battery": (0x07, 0x80, 0x02),
    "charging": (0x07, 0x84, 0x02),
    "polling_rate": (0x00, 0x85, 0x01),
    "dpi": (0x04, 0x85, 0x07),
}


def build(tid: int, cls: int, cid: int, size: int) -> bytes:
    r = bytearray(90)
    r[1] = tid
    r[5] = size
    r[6] = cls
    r[7] = cid
    if cls == 0x04:  # dpi: VARSTORE
        r[8] = 0x01
    crc = 0
    for b in r[2:88]:
        crc ^= b
    r[88] = crc
    return bytes(r)


def query(dev, tid, cls, cid, size):
    dev.send_feature_report(b"\x00" + build(tid, cls, cid, size))
    time.sleep(0.08)
    resp = bytes(dev.get_feature_report(0x00, 91))
    if len(resp) == 91:
        resp = resp[1:]
    return resp


def main() -> None:
    for info in hid.enumerate(VID):
        pid = info["product_id"]
        if pid not in PIDS:
            continue
        path = info["path"]
        print(f"\n== {PIDS[pid]} iface={info['interface_number']} usage_page=0x{info['usage_page']:04X} usage=0x{info['usage']:02X}")
        try:
            dev = hid.device()
            dev.open_path(path)
        except OSError as exc:
            print(f"   open failed: {exc}")
            continue
        for tid in (0x1F, 0xFF, 0x3F):
            try:
                r = query(dev, tid, *COMMANDS["firmware"])
            except (OSError, ValueError) as exc:
                print(f"   tid=0x{tid:02X} feature report failed: {exc}")
                break
            status = r[0] if r else -1
            print(f"   tid=0x{tid:02X} status=0x{status:02X} raw={r[:12].hex(' ')}")
            if status == 0x02:  # success
                for name, (cls, cid, size) in COMMANDS.items():
                    rr = query(dev, tid, cls, cid, size)
                    args = rr[8:8 + size]
                    print(f"     {name:13s} status=0x{rr[0]:02X} args={args.hex(' ')}")
                break
        dev.close()


if __name__ == "__main__":
    sys.exit(main())
