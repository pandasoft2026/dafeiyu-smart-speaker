
import zipfile, sysconfig
site = sysconfig.get_paths()["purelib"]
with zipfile.ZipFile("/data/local/tmp/all_deps.zip") as z:
    z.extractall(site)
print("EXTRACTED to", site)
