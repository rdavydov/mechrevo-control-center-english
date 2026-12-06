"""Patch the supported Mechrevo Control Center build to English."""

import argparse
from hashlib import sha256
from pathlib import Path
import os
import struct
import sys
import tempfile


APP = "蛟龙游戏控制中心"
ORIGINAL_HASH = "9cf8aa88492862c55a2918b59c95c26a7a675cc547bac3c43b1fb6878e347a79"
ENGLISH_HASH = "cb15260cafccea67c6d7074dbb17ad6182e8c3b22cba39068de8daa441d3b24b"

# UI text, with English translations. Spaces in the
# original labels are layout whitespace and are retained automatically.
TRANSLATIONS = {
    '此调整可能会造成系统不稳定，请注意并且小心设定使用。': 'These settings may make the system unstable. Adjust with care.',
    '开启此模式后，请注意噪声将有明显提升': 'This mode noticeably increases fan noise.',
    '重启计算机后，更改将会生效': 'Changes take effect after restarting the computer.',
    '请在AC下打开狂飙模式': 'Connect AC power to enable Turbo mode.',
    '请在AC下打开自定义模式': 'Connect AC power to enable Custom mode.',
    '以后不再提示': "Don't show again",
    '确定': 'OK',
    '取消': 'Cancel',
    '预设色彩': 'Preset colors',
    '应用': 'Apply',
    '检查更新': 'Check for updates',
    '温度': 'Temp.',
    '频率': 'Clock',
    '核心数': 'Cores',
    '核': ' cores',
    'CPU信息': 'CPU info',
    '显存': 'VRAM',
    'GPU信息': 'GPU info',
    '系统容量': 'Capacity',
    '内存信息': 'Memory',
    '可用容量': 'Available',
    '总容量': 'Total',
    '硬盘信息': 'Storage',
    '当前转速': 'Current RPM',
    '最大转速': 'Max RPM',
    '一': '−',
    '风扇信息': 'Fans',
    'CPU温度墙': 'CPU temp. max',
    '长时运行功耗墙': 'Long pwr limit',
    '短时运行功耗墙': 'Short pwr limit',
    '显卡超频': 'GPU OC',
    '退出': 'Exit',
    '自定义模式': 'Custom',
    '办公模式': 'Office',
    '游戏模式': 'Gaming',
    '狂飙模式': 'Turbo',
    '性能设置': 'Performance',
    '键盘灯光亮度': 'Keyboard brightness',
    '氛围灯': 'Accent light',
    '键盘背光颜色': 'Keyboard backlight color',
    '控制方式': 'Control method',
    '快捷键控制': 'Hotkeys',
    '软件控制': 'Software',
    '灯光设置': 'Lighting',
    '独显直连': 'dGPU only',
    '数字键锁定': 'Num Lock',
    '大写键锁定': 'Caps Lock',
    '功能键锁定': 'Fn Lock',
    '触摸板锁定': 'Touchpad lock',
    '关闭OSD显示': 'Disable OSD',
    'Wi-Fi锁定': 'Wi-Fi lock',
    '功能暂不可用，请检查更新': 'Unavailable. Check for updates.',
    '常规设置': 'General settings',
    '设备信息': 'Device info',
    '选项设置': 'Options',
    'Categories': 'Categories',
    'GET STARTED': 'GET STARTED',
}

# BAML v0x60 record encodings used by this assembly. Record sizes below
# exclude the type byte. Variable records include their length field.
SIZED_RECORDS = {5, 6, 15, 16, 17, 18, 20, 25, 27, 28, 29, 30, 31, 32, 36, 38, 51, 52}
FIXED_RECORDS = {
    1: 6, 2: 0, 3: 3, 4: 0, 7: 2, 8: 0, 9: 2, 10: 0, 11: 2, 12: 0,
    13: 2, 14: 0, 33: 4, 34: 4, 35: 6, 37: 4, 39: 9, 40: 9, 41: 0,
    42: 0, 43: 0, 44: 2, 45: 4, 46: 2, 48: 3, 49: 0, 50: 2, 53: 8,
    54: 4, 55: 3, 56: 4,
}
TEXT_FIELDS = {5: 2, 15: 0, 16: 0, 17: 0, 32: 2, 36: 2}


def u32(data, offset):
    return struct.unpack_from("<I", data, offset)[0]


def put_u32(data, offset, value):
    struct.pack_into("<I", data, offset, value)


def align(value, boundary):
    return (value + boundary - 1) & -boundary


def read_7bit(data, offset):
    value = 0
    for shift in range(0, 35, 7):
        byte = data[offset]
        offset += 1
        value |= (byte & 127) << shift
        if byte < 128:
            return value, offset
    raise ValueError("Invalid 7-bit encoded integer")


def encode_7bit(value):
    result = bytearray()
    while value >= 128:
        result.append((value & 127) | 128)
        value >>= 7
    return bytes(result) + bytes([value])


def sized_record(kind, body):
    size = len(body) + 1
    while size != len(body) + len(encode_7bit(size)):
        size = len(body) + len(encode_7bit(size))
    return bytes([kind]) + encode_7bit(size) + body


def baml_records(data):
    header = b"\x0c\0\0\0" + "MSBAML".encode("utf-16le") + b"\0\0\x60\0" * 3
    if not data.startswith(header):
        raise ValueError("Unexpected BAML header")
    start = len(header)
    records = []
    while start < len(data):
        kind = data[start]
        body = start + 1
        if kind in SIZED_RECORDS:
            size, body = read_7bit(data, body)
            end = start + 1 + size
        elif kind in FIXED_RECORDS:
            end = body + FIXED_RECORDS[kind]
        else:
            raise ValueError(f"Unsupported BAML record {kind:#x} at {start:#x}")
        if not body <= end <= len(data):
            raise ValueError("Invalid BAML record size")
        records.append((start, kind, body, end))
        start = end
    return records


def deferred_references(data, records):
    """Yield the location, base, and target of deferred resource offsets."""
    for i, (owner, kind, body, end) in enumerate(records):
        if kind == 37:
            yield owner, body, end, end + u32(data, body)
        if kind not in (38, 39, 40):
            continue
        field = body + (2 if kind == 38 else 3)
        depth = 0
        for start, next_kind, _, _ in records[i:]:
            if next_kind in (40, 48):
                depth += 1
            elif next_kind in (41, 49):
                depth -= 1
            elif not depth and next_kind not in (38, 39, 55):
                yield owner, field, start, start + u32(data, field)
                break
        else:
            raise ValueError("Missing deferred BAML resource value")


def patch_baml(data):
    records = baml_records(data)
    output = bytearray(data[:records[0][0]])
    new_position = {}
    translated = set()
    for start, kind, body, end in records:
        new_position[start] = len(output)
        record = data[start:end]
        if kind in TEXT_FIELDS:
            field = body + TEXT_FIELDS[kind]
            length, text_start = read_7bit(data, field)
            text_end = text_start + length
            text = data[text_start:text_end].decode("utf-8")
            label = text.strip()
            if label in TRANSLATIONS:
                replacement = text.replace(label, TRANSLATIONS[label]).encode("utf-8")
                record = sized_record(
                    kind,
                    data[body:field] + encode_7bit(len(replacement))
                    + replacement + data[text_end:end],
                )
                translated.add(label)
        output.extend(record)
    new_position[len(data)] = len(output)

    for owner, field, base, target in deferred_references(data, records):
        # The key/deferral records themselves keep the same encoded size.
        put_u32(output, new_position[owner] + field - owner,
                new_position[target] - new_position[base])
    return bytes(output), translated


def patch_resource(data):
    # .resources v2 header, hash table and names stay in their original order.
    header_end = 12 + u32(data, 8)
    version, count, type_count = struct.unpack_from("<III", data, header_end)
    if version != 2:
        raise ValueError("Expected .resources version 2")
    pos = header_end + 12
    for _ in range(type_count):
        size, pos = read_7bit(data, pos)
        pos += size
    positions = align(pos, 8) + count * 4
    names = positions + count * 4 + 4
    data_start = u32(data, names - 4)
    header = bytearray(data[:data_start])
    values = bytearray()
    translated = set()
    for index in range(count):
        name_pos = names + u32(data, positions + index * 4)
        name_size, name_start = read_7bit(data, name_pos)
        offset_field = name_start + name_size
        name = data[name_start:offset_field].decode("utf-16le")
        value_pos = data_start + u32(data, offset_field)
        value_type, payload_size_pos = read_7bit(data, value_pos)
        size = u32(data, payload_size_pos)
        if value_type != 33 or not name.endswith(".baml"):
            raise ValueError(f"Unexpected embedded resource {name}")
        payload = data[payload_size_pos + 4:payload_size_pos + 4 + size]
        patched, labels = patch_baml(payload)
        translated.update(labels)
        put_u32(header, offset_field, len(values))
        values.extend(encode_7bit(value_type) + struct.pack("<I", len(patched)) + patched)
    return bytes(header + values), translated


def append_user_string(metadata, text):
    """Append a #US entry, preserving all existing user-string tokens."""
    flags = align(16 + u32(metadata, 12), 4)
    stream_count = struct.unpack_from("<H", metadata, flags + 2)[0]
    stream_header = flags + 4
    streams = {}
    for _ in range(stream_count):
        name_start = stream_header + 8
        name_end = metadata.index(0, name_start)
        streams[bytes(metadata[name_start:name_end])] = stream_header
        stream_header = align(name_end + 1, 4)
    us_header = streams[b"#US"]
    us_start, us_size = struct.unpack_from("<II", metadata, us_header)
    us_end = us_start + us_size

    encoded = text.encode("utf-16le")
    # The #US terminal byte flags characters that need special handling.
    special = any(
        word > 0xff or word in range(1, 9) or word in range(14, 32)
        or word in (0x27, 0x2d, 0x7f)
        for word, in struct.iter_unpack("<H", encoded)
    )
    entry_size = len(encoded) + 1
    prefix = bytes([entry_size]) if entry_size < 128 else struct.pack(">H", 0x8000 | entry_size)
    entry = prefix + encoded + bytes([special])
    entry += bytes(align(len(entry), 4) - len(entry))
    for header in streams.values():
        offset = u32(metadata, header)
        if offset >= us_end:
            put_u32(metadata, header, offset + len(entry))
    put_u32(metadata, us_header + 4, us_size + len(entry))
    metadata[us_end:us_end] = entry
    return 0x70000000 | us_size


def patch_dll(original):
    if sha256(original).hexdigest() != ORIGINAL_HASH:
        raise ValueError("This DLL is not the supported original Control Center 0.3.14 build")

    # The SHA-256 pins the following PE/CLR layout to the inspected build.
    pe = u32(original, 60)
    optional = pe + 24
    cor = 0x208
    metadata_start = 0xA084
    resources_start = 0x17B84
    metadata = bytearray(original[metadata_start:metadata_start + u32(original, cor + 12)])
    resources = original[resources_start:resources_start + u32(original, cor + 28)]
    wpf_size = u32(resources, 0)
    wpf, translated = patch_resource(resources[4:4 + wpf_size])
    warning = "请在AC下打开自定义模式"
    if translated != TRANSLATIONS.keys() - {warning}:
        raise ValueError(f"Missing WPF translations: {TRANSLATIONS.keys() - translated - {warning}}")

    # Keep the embedded native DLL byte-for-byte. Update its ManifestResource
    # row to account for the new length of the WPF resource.
    embedded_dll = resources[108840:]
    patched_resources = bytearray(struct.pack("<I", len(wpf)) + wpf)
    patched_resources.extend(bytes(align(len(patched_resources), 8) - len(patched_resources)))
    put_u32(metadata, 19778 + 12, len(patched_resources))
    patched_resources.extend(embedded_dll)

    string_token = append_user_string(metadata, TRANSLATIONS[warning])

    # Extend the last PE section with the rebuilt CLR metadata and resource
    # directories. The original Authenticode signature is invalid after editing.
    section = optional + 224 + 2 * 40
    section_rva = u32(original, section + 12)
    section_raw = u32(original, section + 20)
    old_raw_size = u32(original, section + 16)
    payload_offset = section_raw + old_raw_size
    output = bytearray(original[:payload_offset])
    metadata_rva = section_rva + old_raw_size
    resource_rva = metadata_rva + len(metadata)
    output.extend(metadata)
    output.extend(patched_resources)
    virtual_size = len(output) - section_raw
    raw_size = align(virtual_size, u32(original, optional + 36))
    output.extend(bytes(raw_size - virtual_size))
    put_u32(output, section + 8, virtual_size)
    put_u32(output, section + 16, raw_size)
    put_u32(output, section + 36, u32(original, section + 36) & ~0x02000000)
    put_u32(output, optional + 8, u32(original, optional + 8) + raw_size - old_raw_size)
    put_u32(output, optional + 56, align(section_rva + virtual_size, u32(original, optional + 32)))
    put_u32(output, optional + 64, 0)  # PE checksum
    struct.pack_into("<II", output, optional + 96 + 4 * 8, 0, 0)
    struct.pack_into("<II", output, cor + 8, metadata_rva, len(metadata))
    struct.pack_into("<II", output, cor + 24, resource_rva, len(patched_resources))
    put_u32(output, 0x3228, string_token)  # ldstr operand for the Custom mode warning
    return bytes(output)


def atomic_write(path, data, *, create_only=False):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temporary_path = Path(temp.name)
        try:
            temp.write(data)
            temp.flush()
            os.fsync(temp.fileno())
            temp.close()
            if create_only:
                # The hard link atomically publishes the verified backup and
                # fails if another invocation has already created it.
                os.link(temporary_path, path)
            else:
                os.replace(temporary_path, path)
        finally:
            temp.close()
            temporary_path.unlink(missing_ok=True)


def default_folder():
    location = Path(sys.executable) if getattr(sys, "frozen", False) else Path(__file__)
    base = location.resolve().parent
    candidates = [base / APP, base.parent / APP]
    if base.name == APP:
        candidates.insert(0, base)
    for variable in ("ProgramFiles(x86)", "ProgramW6432", "ProgramFiles"):
        program_files = os.environ.get(variable)
        if program_files:
            candidates.append(Path(program_files) / APP)
    return next((folder for folder in candidates if (folder / f"{APP}.dll").is_file()),
                candidates[0])


def main():
    # Redirected Windows consoles may use a legacy code page.
    sys.stdout.reconfigure(errors="backslashreplace")
    sys.stderr.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("language", nargs="?", choices=("en",),
                        help="optional English language code")
    parser.add_argument("--folder", type=Path,
                        help=f"folder containing {APP}.dll (standard install is detected)")
    parser.add_argument("--dry-run", action="store_true", help="validate without writing files")
    args = parser.parse_args()
    folder = args.folder if args.folder is not None else default_folder()
    dll = folder.resolve() / f"{APP}.dll"
    backup = dll.with_name(dll.name + ".original")

    try:
        current = dll.read_bytes()
        if sha256(current).hexdigest() == ENGLISH_HASH:
            print(f"English patch is already applied to {dll}")
            return
        patched = patch_dll(current)
        if sha256(patched).hexdigest() != ENGLISH_HASH:
            raise ValueError("Generated patch does not match the expected English DLL")
        if backup.exists() and backup.read_bytes() != current:
            raise ValueError("The existing backup does not match the original DLL")

        if args.dry_run:
            print(f"Validated English patch for {dll}")
            return
        if not backup.exists():
            try:
                atomic_write(backup, current, create_only=True)
            except FileExistsError:
                pass
        if backup.read_bytes() != current:
            raise ValueError("The existing backup does not match the original DLL")
        if dll.read_bytes() != current:
            raise ValueError("The DLL changed while preparing the patch")
        atomic_write(dll, patched)
        print(f"Applied English patch to {dll}")
        print(f"Original backup: {backup}")
    except PermissionError as error:
        parser.exit(1, f"Access denied: {error}\n"
                       "Close Control Center and run the patcher from an administrator terminal "
                       "if the target is under Program Files.\n")
    except (OSError, ValueError, KeyError, struct.error) as error:
        parser.exit(1, f"Patch failed: {error}\n")


if __name__ == "__main__":
    main()
