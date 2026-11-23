"""Nonblocking host-side command lease for a trusted, real-time-paced simulator."""
import math
import socket
import time

TTL = 0.100
REASONS = {"CLEAR", "LIMIT", "BRAKE", "REARM", "INVALID", "STALE_SENSOR", "STALE_PLANNER"}


class Actuator:
    reasons = REASONS
    moving_reasons = {"CLEAR", "LIMIT"}
    def __init__(self):
        self.sent = {}
        self.command_seq = self.source_seq = self.floor = 0
        self.target = self.deadline = 0.
        self.reason = "NO_COMMAND"
        self.speed = 0.
        self.governor_elapsed = None
        self.accepted_generation = 0
        self.infeasible = False

    def expire(self, now):
        if now >= self.deadline:
            if self.target > 0 or self.speed > 0:
                self.floor = max(self.floor, self.accepted_generation)
            self.target, self.reason = 0., "HOST_EXPIRED"

    def ingest(self, fields, now):
        if len(fields) != 11:
            return "FORMAT"
        try:
            cmd, seq, tick, elapsed, ttl = map(int, fields[3:8])
            target, reason, infeasible = float(fields[8]), fields[9], int(fields[10])
        except ValueError:
            return "FORMAT"
        if (cmd <= self.command_seq or seq < self.source_seq or seq not in self.sent):
            return "OLD_OR_UNKNOWN"
        sent, expected_tick, generation, nominal = self.sent[seq]
        if expected_tick != tick or ttl != 100 or elapsed < 0 or reason not in self.reasons or infeasible not in (0, 1):
            return "FORMAT"
        cap = max(0., nominal) if math.isfinite(nominal) else 0.
        if (not math.isfinite(target) or target < 0 or target > cap + 1e-12 or
                (reason not in self.moving_reasons and target != 0)):
            return "FORMAT"
        target = min(target, cap)  # Remove last-decimal wire rounding at the nominal cap.
        if now >= sent + TTL:
            return "EXPIRED_SOURCE"
        self.command_seq, self.source_seq = cmd, seq
        self.deadline = sent + TTL
        self.governor_elapsed, self.infeasible = elapsed, bool(infeasible)
        self.accepted_generation = generation
        if generation <= self.floor and target > 0:
            self.target, self.reason = 0., "HOST_REARM"
        else:
            self.target, self.reason = target, reason
        return "APPLIED"


class GovernorLink:
    """Each run pins one UDP peer, run ID and declared profile. Call from the host actuator loop."""
    version = "LW1"
    hello_suffix = ""
    def __init__(self, peer, run_id, profile):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.connect(peer)
        self.sock.setblocking(False)
        self.run_id, self.profile = run_id, profile
        self.actuator = Actuator()
        self.probe = self.seq = 0
        self.delayed = []
        self.rejected = {}
        self.sensor_age_ms = self.planner_age_ms = 0
        self.packet_observer = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.sock.close()

    def exchange(self, *, tick, sim_ms, measured_ms, sample_wall, planner_wall,
                 speed, clearance, nominal, generation, valid=True,
                 delivery_delay_s=0., offline=False, state_tail=""):
        now = time.monotonic()
        actuator = self.actuator
        actuator.speed = speed
        actuator.expire(now)
        if not offline:
            for _ in range(64):
                try:
                    data = self.sock.recv(512)
                except BlockingIOError:
                    break
                except OSError:
                    self.rejected["SOCKET_RX"] = self.rejected.get("SOCKET_RX", 0) + 1
                    break
                packet = data.decode("ascii", errors="replace")
                if self.packet_observer:
                    self.packet_observer("rx", packet, time.monotonic())
                fields = packet.split()
                if len(fields) < 3 or fields[0] != self.version or fields[2] != self.run_id:
                    continue
                if fields[1] == "P" and len(fields) == 4 and fields[3].isdigit():
                    self.probe = max(self.probe, int(fields[3]))
                if fields[1] == "C":
                    self.delayed.append((now + delivery_delay_s, fields))
            if self.probe:
                self.seq += 1
                sent = time.monotonic()
                self.sensor_age_ms = math.ceil((sent - sample_wall) * 1000)
                self.planner_age_ms = math.ceil((sent - planner_wall) * 1000)
                actuator.sent[self.seq] = (sent, tick, generation, nominal)
                actuator.sent.pop(self.seq - 64, None)
                record = (f"{self.version} S {self.run_id} {self.seq} {tick} {self.probe} {sim_ms} {measured_ms} "
                          f"{self.sensor_age_ms} {self.planner_age_ms} {int(valid)} {generation} "
                          f"{self.profile} 1 {speed:.17g} {clearance:.17g} {nominal:.17g}{state_tail}")
            else:
                record = f"{self.version} H {self.run_id}{self.hello_suffix}"
            try:
                self.sock.send(record.encode("ascii"))
            except OSError:
                self.rejected["SOCKET_TX"] = self.rejected.get("SOCKET_TX", 0) + 1
            else:
                if self.packet_observer:
                    self.packet_observer("tx", record, time.monotonic())
        pending = []
        for release, fields in self.delayed:
            if release > now:
                pending.append((release, fields))
            else:
                verdict = actuator.ingest(fields, time.monotonic())
                if verdict != "APPLIED":
                    self.rejected[verdict] = self.rejected.get(verdict, 0) + 1
        self.delayed = pending
        actuator.expire(time.monotonic())
        return actuator
