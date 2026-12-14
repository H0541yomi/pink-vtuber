"""Edit VRoid Studio slider values in a .vroid project file without the GUI (HANDOFF section 8, headless edits).

A .vroid file is a ZIP; its v1model/data.bin is a Protocol Buffers message without a published schema. Every
face and body slider is stored as a small message {1: parameter name, 2: float weight}, embedded as field 2 of a
parameter list; a weight of 0 is stored by leaving field 2 out. The same names also appear in "transferable group"
descriptors, embedded as field 3; the app writes no weights there, so those stay untouched. Positive and negative slider directions are separate parameters (for example the GUI's
"Eye Size X" = 0.5 writes eyeSizeX = 0.5; a negative value goes to eyeSizeXShrink). Verified on 2026-12-08 with
VRoid Studio 2.17.1: setting Eye Size X to 0.5 in the GUI changed exactly that one float in data.bin.

This script parses the wire format generically, changes only the parameter messages it is asked to change, and
keeps every other byte as it was, so the app reads the file like one it saved itself.
Run:
    python3 v3/vroid_parameters.py IN.vroid --list
    python3 v3/vroid_parameters.py IN.vroid OUT.vroid name=value [name=value ...]
"""
import struct
import sys
import zipfile

DATA_ENTRY = "v1model/data.bin"


def read_varint(buffer, position):
    """Decode a protobuf varint at position; return (value, next position). Raises ValueError when truncated."""
    result, shift = 0, 0
    while True:
        if position >= len(buffer) or shift > 63:
            raise ValueError("bad varint")
        byte = buffer[position]
        position += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result, position
        shift += 7


def write_varint(value):
    """Encode a non-negative integer as a protobuf varint."""
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def parse(buffer):
    """Parse a serialized message into a list of (field number, wire type, raw value bytes or int). Raises
    ValueError when the bytes are not a well-formed message (used to tell sub-messages from strings)."""
    fields, position = [], 0
    while position < len(buffer):
        tag, position = read_varint(buffer, position)
        field, wire = tag >> 3, tag & 7
        if field == 0:
            raise ValueError("field 0")
        if wire == 0:
            value, position = read_varint(buffer, position)
        elif wire == 1:
            value, position = buffer[position:position + 8], position + 8
        elif wire == 2:
            length, position = read_varint(buffer, position)
            value, position = buffer[position:position + length], position + length
        elif wire == 5:
            value, position = buffer[position:position + 4], position + 4
        else:
            raise ValueError(f"wire type {wire}")
        if position > len(buffer):
            raise ValueError("truncated")
        fields.append((field, wire, value))
    return fields


def serialize(fields):
    """Serialize a list of (field number, wire type, value) back to bytes (inverse of parse)."""
    out = bytearray()
    for field, wire, value in fields:
        out += write_varint(field << 3 | wire)
        if wire == 0:
            out += write_varint(value)
        elif wire == 2:
            out += write_varint(len(value)) + value
        else:
            out += value
    return bytes(out)


def parameter_name(fields):
    """Return the name if a parsed message is a slider parameter ({1: name} plus an optional {2: float}), else
    None."""
    if not fields or fields[0][:2] != (1, 2) or any(field not in (1, 2) for field, _, _ in fields):
        return None
    if len(fields) > 2 or (len(fields) == 2 and fields[1][:2] != (2, 5)):
        return None
    try:
        name = fields[0][2].decode("ascii")
    except UnicodeDecodeError:
        return None
    return name if name.replace("_", "").isalnum() else None


def visit(buffer, callback, depth=0, field_number=None):
    """Walk every sub-message of buffer depth first. callback(fields, field_number) gets each message and the field
    number it is embedded under; it may return replacement fields. Changed sub-messages are re-serialized and their
    parents' lengths fixed. Returns (bytes, changed)."""
    try:
        fields = parse(buffer)
    except ValueError:
        return buffer, False
    replacement = callback(fields, field_number)
    if replacement is not None:
        return serialize(replacement), True
    changed = False
    if depth < 40:
        for index, (field, wire, value) in enumerate(fields):
            if wire == 2 and len(value) >= 2:
                new_value, child_changed = visit(value, callback, depth + 1, field)
                if child_changed:
                    fields[index] = (field, wire, new_value)
                    changed = True
    return (serialize(fields), True) if changed else (buffer, False)


def float_of(fields):
    """Weight of a parameter message (0.0 when field 2 is absent)."""
    return struct.unpack("<f", fields[1][2])[0] if len(fields) == 2 else 0.0


def list_parameters(data):
    """Return [(section, name, weight)] for every slider parameter, in file order; the section is the last
    "TransferableType.N00.<Section>" string seen before it."""
    found, section = [], [""]

    def callback(fields, field_number):
        """Record parameters and section names; never replaces anything."""
        name = parameter_name(fields) if field_number == 2 else None
        if name is not None:
            found.append((section[0], name, float_of(fields)))
            return None
        for field, wire, value in fields:
            if wire == 2 and value.startswith(b"TransferableType.N00."):
                section[0] = value.decode("ascii", "replace").split(".")[-1]
        return None

    visit(data, callback)
    return found


def set_parameters(data, values):
    """Return data with each named parameter set to its weight (0 removes field 2) and the set of names found.
    Every occurrence of a name is changed (a name appears once per section in files seen so far)."""
    seen = set()

    def callback(fields, field_number):
        """Replace a parameter message whose name is in values."""
        name = parameter_name(fields) if field_number == 2 else None
        if name is None or name not in values:
            return None
        seen.add(name)
        weight = values[name]
        new_fields = [fields[0]]
        if weight != 0.0:
            new_fields.append((2, 5, struct.pack("<f", weight)))
        return new_fields

    new_data, _ = visit(data, callback)
    return new_data, seen


def rewrite_zip(source, target, data):
    """Copy a .vroid ZIP, replacing v1model/data.bin, keeping every other entry and its order."""
    with zipfile.ZipFile(source) as reader, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as writer:
        for info in reader.infolist():
            payload = data if info.filename == DATA_ENTRY else reader.read(info.filename)
            writer.writestr(info, payload, compress_type=zipfile.ZIP_DEFLATED)


def self_check(data):
    """Round-trip check: parsing and re-serializing every message without changes gives identical bytes."""
    unchanged, changed = visit(data, lambda fields, field_number: None)
    assert not changed and unchanged == data
    assert serialize(parse(data)) == data


def main():
    """Command line: list parameters, or write a copy with new parameter weights."""
    arguments = sys.argv[1:]
    source = arguments[0]
    with zipfile.ZipFile(source) as reader:
        data = reader.read(DATA_ENTRY)
    self_check(data)
    if "--list" in arguments:
        for section, name, weight in list_parameters(data):
            if not all(character in "0123456789abcdef" for character in name):  # skip hashed internal ids
                print(f"{section:16s} {name:28s} {weight:.3f}")
        return
    target = arguments[1]
    values = {}
    for assignment in arguments[2:]:
        name, value = assignment.split("=", 1)
        values[name] = float(value)
    new_data, seen = set_parameters(data, values)
    missing = set(values) - seen
    if missing:
        raise SystemExit(f"parameters not found: {sorted(missing)}")
    rewrite_zip(source, target, new_data)
    print(f"WROTE {target}: {len(values)} parameters set")


if __name__ == "__main__":
    main()
