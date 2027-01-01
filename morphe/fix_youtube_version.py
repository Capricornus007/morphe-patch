#!/usr/bin/env python3
"""把 YouTube APK 的 versionName 從「X.Y.Z-BETA」改成純數字「X.Y.Z」。

版本號自動偵測：掃 AndroidManifest.xml 字串池，任何 ^\\d+(\\.\\d+)+-BETA$
字串都原地去掉 -BETA 後綴（新字串較短，原地覆寫並更新 length 欄位，
其餘字串 offset 不受影響）——以後換新版 APK 不用改腳本。

用法: fix_youtube_version.py <src.apk|src.apkm> <dst>
（沿革：21.46.520-BETA → 21.46.520；本次 21.46.522-BETA → 21.46.522）
2027-01-01：支援 .apkm/.xapk 容器（APKPure 原簽拆分包）：manifest 在內層
base apk（如 com.google.android.youtube.apk）裡，原地改完再寫回容器。
"""
import io, zipfile, struct, sys, re

PAT = re.compile(r'^\d+(\.\d+)+-BETA$')

def main():
    src, dst = sys.argv[1], sys.argv[2]
    with zipfile.ZipFile(src) as z:
        names = z.namelist()
        inner_name = None  # 容器（.apkm/.xapk）時指向內層 base apk
        if 'AndroidManifest.xml' in names:
            data = bytearray(z.read('AndroidManifest.xml'))
        else:
            inner_name = next((n for n in names if n.endswith('.apk')
                               and not n.startswith('config.')), None)
            if inner_name is None:
                inner_name = next(n for n in names if n.endswith('.apk'))
            inner = zipfile.ZipFile(z.open(inner_name))
            data = bytearray(inner.read('AndroidManifest.xml'))
            print('container source: patching manifest inside %s' % inner_name)

    type_, hsize, size = struct.unpack_from('<HHI', data, 0)
    assert type_ == 0x0003
    off = hsize
    type_, hsize2, size2 = struct.unpack_from('<HHI', data, off)
    assert type_ == 0x0001, 'first chunk is not string pool'
    stringCount, styleCount, flags, stringsStart, stylesStart = struct.unpack_from('<IIIII', data, off + 8)
    assert not (flags & 0x100), 'expected UTF-16 string pool'
    offsets_pos = off + hsize2
    string_data_pos = off + stringsStart

    def read_u16_string(pos):
        first = struct.unpack_from('<H', data, pos)[0]
        if first & 0x8000:
            length = ((first & 0x7FFF) << 16) | struct.unpack_from('<H', data, pos + 2)[0]
            hdr = 4
        else:
            length = first
            hdr = 2
        raw = data[pos + hdr: pos + hdr + length * 2]
        return length, hdr, raw.decode('utf-16-le')

    replaced = 0
    for i in range(stringCount):
        soff = struct.unpack_from('<I', data, offsets_pos + i * 4)[0]
        pos = string_data_pos + soff
        length, hdr, s = read_u16_string(pos)
        if PAT.match(s):
            new = s[:-len('-BETA')]
            new_bytes = new.encode('utf-16-le')
            struct.pack_into('<H', data, pos, len(new))
            data[pos + 2: pos + 2 + len(new_bytes)] = new_bytes
            struct.pack_into('<H', data, pos + 2 + len(new_bytes), 0)
            replaced += 1
            print('replaced %r -> %r (string #%d, pool offset %d)' % (s, new, i, soff))

    print('total replaced:', replaced)
    # 非 BETA 版（如 YT Music 9.46.51 正式版）沒有可去的後綴：原樣複製即可，
    # 不視為錯誤（auto-track 對四 App 共用此步，run #2 實測）。
    if replaced == 0:
        print('no X.Y.Z-BETA versionName found; copying source as-is')

    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            buf = zin.read(item.filename)
            if item.filename == 'AndroidManifest.xml':
                buf = bytes(data)
            elif inner_name is not None and item.filename == inner_name:
                # 容器：重寫內層 base apk 的 AndroidManifest.xml
                inner_src = zipfile.ZipFile(zin.open(item.filename))
                ibuf = io.BytesIO()
                with zipfile.ZipFile(ibuf, 'w', zipfile.ZIP_DEFLATED) as izout:
                    for i2 in inner_src.infolist():
                        b2 = inner_src.read(i2.filename)
                        if i2.filename == 'AndroidManifest.xml':
                            b2 = bytes(data)
                        izout.writestr(i2, b2)
                buf = ibuf.getvalue()
            zout.writestr(item, buf)
    print('written:', dst)

if __name__ == '__main__':
    main()
