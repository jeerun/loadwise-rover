"""Read the cart's Gazebo solver contact topic through the gz-transport 13 C interface."""
import base64
import ctypes as C
from ctypes.util import find_library
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys
import threading
import time

TOPIC = b"/loadwise/crossing/contact"
CALLBACK = C.CFUNCTYPE(None, C.c_void_p, C.c_size_t, C.c_char_p, C.c_void_p)


def varint(data, index):
    value = 0
    for shift in range(0, 70, 7):
        if index >= len(data):
            raise ValueError("Truncated gz.msgs protobuf integer")
        byte = data[index]
        index += 1
        value |= (byte & 127) << shift
        if not byte & 128:
            return value, index
    raise ValueError("Oversized gz.msgs protobuf integer")


def fields(data):
    """Read the scalar and embedded-message wire types used by gz-msgs10."""
    index = 0
    while index < len(data):
        tag, index = varint(data, index)
        wire = tag & 7
        if tag >> 3 == 0:
            raise ValueError("Invalid gz.msgs field number")
        if wire == 0:
            value, index = varint(data, index)
        else:
            if wire == 2:
                size, index = varint(data, index)
            elif wire in (1, 5):
                size = 8 if wire == 1 else 4
            else:
                raise ValueError("Unsupported gz.msgs field encoding")
            if index + size > len(data):
                raise ValueError("Truncated gz.msgs contact message")
            value = data[index:index+size]
            index += size
        yield tag >> 3, value


def stamp(header):
    raw = dict(fields(header)).get(1)
    if raw is None:
        return None
    moment = dict(fields(raw))
    return moment.get(1, 0) + moment.get(2, 0) * 1e-9


def entity(data):
    values = dict(fields(data))
    return {"id":values.get(2, 0), "name":values.get(3, b"").decode("utf-8")}


def decode(packet):
    # Contacts.header=1, Contacts.contact=2; Contact.header=1, collision1=2,
    # collision2=3, repeated position=4. Preserve the original protobuf for re-decoding.
    envelope = list(fields(packet))
    msg_time = next((stamp(v) for k,v in envelope if k == 1), None)
    records = []
    for number, value in envelope:
        if number != 2:
            continue
        contact = list(fields(value))
        data = dict(contact)
        at = stamp(data.get(1, b""))
        records.append(dict(sim_s=at if at is not None else msg_time, collision1=entity(data[2]),
                            collision2=entity(data[3]), points=sum(k == 4 for k,_ in contact)))
    return records


class ContactRecorder:
    def __init__(self):
        self.entities = {}
        self.packets = []
        self.unexpected = []
        self.lock = threading.Lock()
        if os.name == "nt":
            bin_dir = Path(sys.prefix)/"Library/bin"
            self.dll_dir = os.add_dll_directory(bin_dir)
            path = str(bin_dir/"gz-transport13.dll")
        else:
            path = find_library("gz-transport13")
            if not path:
                raise RuntimeError("gz-transport13 is required for contact acquisition")
        lib = self.lib = C.CDLL(path)
        lib.gzTransportNodeCreate.argtypes = [C.c_char_p]
        lib.gzTransportNodeCreate.restype = C.c_void_p
        lib.gzTransportSubscribe.argtypes = [C.c_void_p, C.c_char_p, CALLBACK, C.c_void_p]
        lib.gzTransportSubscribe.restype = C.c_int
        lib.gzTransportUnsubscribe.argtypes = [C.c_void_p, C.c_char_p]
        lib.gzTransportNodeDestroy.argtypes = [C.POINTER(C.c_void_p)]
        lib.gzTransportNodeDestroy.restype = None
        self.node = C.c_void_p(lib.gzTransportNodeCreate(None))
        if not self.node:
            raise RuntimeError("Cannot create Gazebo contact subscriber")

        @CALLBACK
        def receive(address, size, msg_type, _):
            with self.lock:
                if msg_type == b"gz.msgs.Contacts":
                    self.packets.append(C.string_at(address, size))
                else:
                    self.unexpected.append(msg_type)
        self.callback = receive
        if lib.gzTransportSubscribe(self.node, TOPIC, self.callback, None) != 0:
            lib.gzTransportNodeDestroy(C.byref(self.node))
            raise RuntimeError("Cannot subscribe to cart contact topic")

    def finish(self, out):
        # The fixture is stopped. Drain the local transport queue before freeing callback storage.
        time.sleep(.15)
        if self.lib.gzTransportUnsubscribe(self.node, TOPIC) != 0:
            raise RuntimeError("Cannot close contact subscription")
        self.lib.gzTransportNodeDestroy(C.byref(self.node))
        with self.lock:
            packets = list(self.packets)
        if self.unexpected:
            raise ValueError("Unexpected message type on cart contact topic")
        contacts = [row for packet in packets for row in decode(packet)]
        raw = gzip.compress(json.dumps([base64.b64encode(p).decode("ascii") for p in packets],
                                       separators=(",", ":")).encode("ascii"), mtime=0)
        out = Path(out)
        (out/"contact-packets.json.gz").write_bytes(raw)
        result = dict(schema="loadwise-crossing-contacts/1", topic=TOPIC.decode(), transport="gz-transport13",
                      message_type="gz.msgs.Contacts", message_count=len(packets), contacts=contacts,
                      entities=self.entities, packets_sha256=hashlib.sha256(raw).hexdigest(),
                      clock="Gazebo contact message header in simulated seconds",
                      interpretation="The Gazebo contact sensor reports positive solver events. An empty journal alone does not prove separation.")
        (out/"contacts.json").write_bytes((json.dumps(result, indent=2, allow_nan=False)+"\n").encode())
        return result
