"""
Diagnosis koneksi F455 <-> rsid_py. Jalankan (venv aktif, tutup rsid-viewer dulu):

    python -m face_service.diagnose_device
    python -m face_service.diagnose_device COM9        # paksa port

Mencetak: versi Python, lokasi/versi rsid_py, isi modul, port COM, hasil mencoba tiap bentuk
konstruktor, dan daftar user di kamera. Kirim keluarannya kalau masih gagal.
"""
import platform
import sys
import traceback


def main():
    port = sys.argv[1] if len(sys.argv) > 1 else ""
    print("Python      :", sys.version.split()[0], platform.architecture()[0], platform.system())
    try:
        import rsid_py
    except Exception as e:
        print("rsid_py     : GAGAL diimpor ->", e)
        print("\nLangkah: pip install realsenseid==<versi yang cocok dengan firmware>  (lihat face_service/FIRMWARE.md)")
        return 1
    print("rsid_py     :", getattr(rsid_py, "__file__", "?"))
    print("versi       :", getattr(rsid_py, "__version__", "(tidak ada atribut __version__)"))
    names = [n for n in dir(rsid_py) if not n.startswith("_")]
    print("isi modul   :", ", ".join(names))
    print("discover_devices :", "ADA" if hasattr(rsid_py, "discover_devices") else "tidak ada (versi lama: butuh port manual)")

    try:
        from serial.tools import list_ports
        ports = list(list_ports.comports())
        print("\nPort COM    :", ", ".join(f"{p.device} [{p.description}] vid:pid={p.vid}:{p.pid}" for p in ports) or "(tidak ada)")
    except Exception as e:
        print("\nPort COM    : tidak bisa membaca (", e, ")")

    dev_type = None
    if hasattr(rsid_py, "discover_devices"):
        try:
            devs = list(rsid_py.discover_devices())
            print("discover_devices() ->", len(devs), "perangkat")
            for d in devs:
                print("   ", {k: getattr(d, k, None) for k in ("serial_port", "device_type", "serial_number")})
            if devs:
                port = port or str(getattr(devs[0], "serial_port", ""))
                dev_type = getattr(devs[0], "device_type", None)
        except Exception:
            print("discover_devices() GAGAL:")
            traceback.print_exc()
    if not port:
        print("\nTidak ada port. Jalankan ulang dengan port, mis.:  python -m face_service.diagnose_device COM9")
        return 1

    forms = []
    if dev_type is not None:
        forms.append((f"FaceAuthenticator(device_type, '{port}')", (dev_type, port)))
    forms.append((f"FaceAuthenticator('{port}')", (port,)))
    for label, args in forms:
        print("\nMencoba", label)
        try:
            with rsid_py.FaceAuthenticator(*args) as f:
                print("  TERHUBUNG. Fungsi:", ", ".join(n for n in dir(f) if not n.startswith("_")))
                try:
                    print("  user terdaftar:", list(f.query_user_ids()))
                except Exception as e:
                    print("  query_user_ids gagal:", e)
            print("  -> bentuk ini BENAR untuk versi rsid_py Anda.")
            return 0
        except TypeError as e:
            print("  TypeError (bentuk konstruktor tidak cocok):", e)
        except Exception as e:
            print("  GAGAL:", type(e).__name__, e)
            print("  -> Biasanya: versi rsid_py tidak cocok dengan firmware, port salah, atau port dipegang rsid-viewer.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
