"""MPU6050 / MPU6500 register-level driver for raw FIFO acquisition over I2C. Standard library only.

The driver never filters, scales, offsets or corrects anything: it writes the configuration, reads it back,
and returns the FIFO bytes as they are. Unit conversion lives in `units.py` and is applied only to derived
columns; raw register values are always kept.

Sources (read 2026-12-12):
  [RM6050] MPU-6000 and MPU-6050 Register Map and Descriptions, RM-MPU-6000A-00 rev 4.0 (03/09/2012):
    sec. 3   reset value 0x00 for all registers except 107 (PWR_MGMT_1) = 0x40 and 117 (WHO_AM_I) = 0x68
    sec. 4.2 Sample Rate = Gyroscope Output Rate / (1 + SMPLRT_DIV); 1 kHz when the DLPF is enabled
    sec. 4.3 DLPF_CFG = 3: accelerometer 44 Hz / 4.9 ms, gyroscope 42 Hz / 4.8 ms, Fs 1 kHz
    sec. 4.4/4.5 FS_SEL = 0: +-250 deg/s, 131 LSB/(deg/s); AFS_SEL = 0: +-2 g, 16384 LSB/g
    sec. 4.7 FIFO_EN bits: TEMP 7, XG 6, YG 5, ZG 4, ACCEL 3
    sec. 4.16/4.17 INT_ENABLE FIFO_OFLOW_EN bit 4; INT_STATUS FIFO_OFLOW_INT bit 4, cleared by reading
    sec. 4.19 Temperature in degrees C = TEMP_OUT / 340 + 36.53
    sec. 4.29 USER_CTRL FIFO_EN bit 6; FIFO_RESET bit 2 "resets the FIFO buffer when set to 1 while FIFO_EN
             equals 0", then clears itself
    sec. 4.30 CLKSEL = 1: PLL with X axis gyroscope reference; DEVICE_RESET bit 7
    sec. 4.32 FIFO_COUNT: 16-bit byte count, read high byte first
    sec. 4.33 FIFO data is written in order of register number; on overflow "the oldest data will be lost"
    sec. 4.34 WHO_AM_I = 0x68
  [RM9250] MPU-9250 Register Map and Descriptions, RM-MPU-9250A-00 rev 1.4, used for the MPU6500 because the
    MPU-6500 map (RM-MPU-6500A-00) could not be downloaded (TDK server HTTP 503 on 2026-12-12). Same register
    set for everything used here, but NOT verified against the MPU-6500 document itself:
    reset value 0x00 except PWR_MGMT_1 = 0x01; CONFIG bit 6 FIFO_MODE (0: overwrite oldest when full);
    DLPF_CFG = 3 with FCHOICE_B = 00: gyro 41 Hz / 5.9 ms, temperature 42 Hz / 4.8 ms, 1 kHz;
    ACCEL_CONFIG2 (0x1D) [3] accel_fchoice_b, [2:0] A_DLPF_CFG; A_DLPF_CFG = 3: 41 Hz / 11.80 ms, 1 kHz;
    FIFO_COUNTH [4:0]; FIFO_RST auto-clears; TEMP_degC = (TEMP_OUT - RoomTemp_Offset)/Temp_Sensitivity + 21.
  [LINUX] Linux kernel drivers/iio/imu/inv_mpu6050 (master, read 2026-12-12): FIFO size 512 bytes for MPU6500,
    1024 for MPU6050; temperature scale/offset that work out to 333.87 LSB/degC, 21 degC (MPU6500) and
    340 LSB/degC, 36.53 degC (MPU6050); WHO_AM_I 0x70 = MPU6500.
"""
from dataclasses import dataclass, field
import struct
import time

# ---- Register addresses (decimal in brackets) ----
SELF_TEST_X_GYRO = 0x00        # MPU6500 [0]; 0x00-0x02 factory self-test values
SELF_TEST_X = 0x0D             # MPU6050 [13]; 0x0D-0x10. MPU6500: SELF_TEST_X_ACCEL 0x0D-0x0F
XG_OFFS_USR = 0x13             # [19] gyro user offset registers 0x13-0x18 (reset 0x00): must stay zero
SMPLRT_DIV = 0x19              # [25]
CONFIG = 0x1A                  # [26]
GYRO_CONFIG = 0x1B             # [27]
ACCEL_CONFIG = 0x1C            # [28]
ACCEL_CONFIG2 = 0x1D           # [29] MPU6500 only
FIFO_EN = 0x23                 # [35]
INT_PIN_CFG = 0x37             # [55]
INT_ENABLE = 0x38              # [56]
INT_STATUS = 0x3A              # [58]
ACCEL_XOUT_H = 0x3B            # [59]
SIGNAL_PATH_RESET = 0x68       # [104]
USER_CTRL = 0x6A               # [106]
PWR_MGMT_1 = 0x6B              # [107]
PWR_MGMT_2 = 0x6C              # [108]
FIFO_COUNT_H = 0x72            # [114]
FIFO_R_W = 0x74                # [116]
WHO_AM_I = 0x75                # [117]

REGISTER_NAMES = {
    SMPLRT_DIV: "SMPLRT_DIV", CONFIG: "CONFIG", GYRO_CONFIG: "GYRO_CONFIG", ACCEL_CONFIG: "ACCEL_CONFIG",
    ACCEL_CONFIG2: "ACCEL_CONFIG2", FIFO_EN: "FIFO_EN", INT_PIN_CFG: "INT_PIN_CFG", INT_ENABLE: "INT_ENABLE",
    USER_CTRL: "USER_CTRL", PWR_MGMT_1: "PWR_MGMT_1", PWR_MGMT_2: "PWR_MGMT_2", WHO_AM_I: "WHO_AM_I",
    INT_STATUS: "INT_STATUS", SIGNAL_PATH_RESET: "SIGNAL_PATH_RESET",
}

# ---- Bits ----
FIFO_EN_TEMP, FIFO_EN_XG, FIFO_EN_YG, FIFO_EN_ZG, FIFO_EN_ACCEL = 0x80, 0x40, 0x20, 0x10, 0x08
USER_CTRL_FIFO_EN, USER_CTRL_FIFO_RESET = 0x40, 0x04
INT_FIFO_OFLOW = 0x10
PWR_DEVICE_RESET, PWR_SLEEP = 0x80, 0x40

# One FIFO packet with accelerometer, temperature and gyroscope enabled: registers 0x3B-0x48 in register order.
PACKET_BYTES = 14
PACKET_FORMAT = ">7h"          # big-endian signed 16 bit: ax, ay, az, temp, gx, gy, gz
PACKET_FIELDS = ("ax", "ay", "az", "temp", "gx", "gy", "gz")
SMBUS_BLOCK_MAX = 32           # Linux I2C_SMBUS_BLOCK_MAX

ACCEL_LSB_PER_G = {0: 16384.0, 1: 8192.0, 2: 4096.0, 3: 2048.0}      # [RM6050] sec. 4.18
GYRO_LSB_PER_DPS = {0: 131.0, 1: 65.5, 2: 32.8, 3: 16.4}             # [RM6050] sec. 4.20
ACCEL_RANGE_G = {0: 2, 1: 4, 2: 8, 3: 16}
GYRO_RANGE_DPS = {0: 250, 1: 500, 2: 1000, 3: 2000}
RAIL_COUNTS = (-32768, 32767)

# Gyro (and on MPU6050 also accelerometer) filter per DLPF_CFG: (bandwidth Hz, delay ms).
DLPF_MPU6050 = {1: {"accel": (184, 2.0), "gyro": (188, 1.9)}, 2: {"accel": (94, 3.0), "gyro": (98, 2.8)},
                3: {"accel": (44, 4.9), "gyro": (42, 4.8)}, 4: {"accel": (21, 8.5), "gyro": (20, 8.3)},
                5: {"accel": (10, 13.8), "gyro": (10, 13.4)}, 6: {"accel": (5, 19.0), "gyro": (5, 18.6)}}
DLPF_MPU6500_GYRO = {1: (184, 2.9), 2: (92, 3.9), 3: (41, 5.9), 4: (20, 9.9), 5: (10, 17.85), 6: (5, 33.48)}
DLPF_MPU6500_ACCEL = {0: (460, 1.94), 1: (184, 5.80), 2: (92, 7.80), 3: (41, 11.80), 4: (20, 19.80),
                      5: (10, 35.70), 6: (5, 66.96), 7: (460, 1.94)}


class SensorError(RuntimeError):
    """The sensor cannot be used as configured (unknown identity, register readback mismatch)."""


@dataclass(frozen=True)
class Model:
    name: str
    who_am_i: int
    fifo_bytes: int
    temp_lsb_per_c: float
    temp_offset_c: float
    temp_formula: str
    pwr_mgmt_1_reset: int
    has_accel_config2: bool
    fifo_count_mask: int
    fingerprint_registers: tuple
    sources: tuple

    def temperature_c(self, raw):
        return raw / self.temp_lsb_per_c + self.temp_offset_c


MODELS = {
    0x68: Model("MPU6050", 0x68, 1024, 340.0, 36.53, "temperature_c = raw_temp / 340 + 36.53", 0x40, False, 0xFFFF,
                (0x0D, 0x0E, 0x0F, 0x10, 0x06, 0x07, 0x08, 0x09, 0x0A, 0x0B),
                ("RM-MPU-6000A-00 rev 4.0", "Linux inv_mpu6050 (FIFO size)")),
    0x70: Model("MPU6500", 0x70, 512, 333.87, 21.0, "temperature_c = raw_temp / 333.87 + 21.0", 0x01, True, 0x1FFF,
                (0x00, 0x01, 0x02, 0x0D, 0x0E, 0x0F, 0x77, 0x78, 0x7A, 0x7B, 0x7D, 0x7E),
                ("RM-MPU-9250A-00 rev 1.4 (fallback; MPU-6500 map not downloadable)",
                 "Linux inv_mpu6050 (FIFO size, temperature constants)")),
}


@dataclass(frozen=True)
class Settings:
    """What the recorder asks for. Defaults: 100 Hz, DLPF_CFG 3, +-2 g, +-250 deg/s, FIFO accel+gyro+temp."""
    smplrt_div: int = 9
    dlpf_cfg: int = 3
    gyro_fs_sel: int = 0
    accel_afs_sel: int = 0
    accel_dlpf_cfg_mpu6500: int = 3
    clock_source: int = 1
    fifo_accel: bool = True
    fifo_gyro_xyz: bool = True
    fifo_temperature: bool = True

    def __post_init__(self):
        if not 1 <= self.dlpf_cfg <= 6:
            raise ValueError("dlpf_cfg must be 1-6: only then is the gyro output rate 1 kHz and SMPLRT_DIV defined")
        if not 0 <= self.smplrt_div <= 255:
            raise ValueError("smplrt_div must be 0-255")
        if self.gyro_fs_sel not in GYRO_LSB_PER_DPS or self.accel_afs_sel not in ACCEL_LSB_PER_G:
            raise ValueError("full-scale selections must be 0-3")
        if not 0 <= self.accel_dlpf_cfg_mpu6500 <= 7:
            raise ValueError("accel_dlpf_cfg_mpu6500 must be 0-7")
        if self.clock_source not in (1, 2, 3):
            raise ValueError("clock_source must be a gyro PLL reference (1-3)")
        if not (self.fifo_accel and self.fifo_gyro_xyz and self.fifo_temperature):
            raise ValueError("this recorder parses 14-byte packets: accel, temperature and gyro must all be in FIFO")

    @property
    def sample_rate_hz(self):
        return 1000.0 / (1 + self.smplrt_div)

    @property
    def period_ns(self):
        return (1 + self.smplrt_div) * 1_000_000

    @property
    def fifo_en_value(self):
        value = 0
        if self.fifo_temperature:
            value |= FIFO_EN_TEMP
        if self.fifo_gyro_xyz:
            value |= FIFO_EN_XG | FIFO_EN_YG | FIFO_EN_ZG
        if self.fifo_accel:
            value |= FIFO_EN_ACCEL
        return value

    def register_plan(self, model):
        """Ordered (register, value) pairs written after the device reset; all are read back."""
        plan = [
            (PWR_MGMT_1, self.clock_source),            # SLEEP = 0, CYCLE = 0, TEMP_DIS = 0, CLKSEL
            (PWR_MGMT_2, 0x00),                          # every axis on
            (SMPLRT_DIV, self.smplrt_div),
            (CONFIG, self.dlpf_cfg),                     # FIFO_MODE (MPU6500) = 0, EXT_SYNC_SET = 0
            (GYRO_CONFIG, self.gyro_fs_sel << 3),        # no self-test, FCHOICE_B (MPU6500) = 00
            (ACCEL_CONFIG, self.accel_afs_sel << 3),     # no self-test
        ]
        if model.has_accel_config2:
            plan.append((ACCEL_CONFIG2, self.accel_dlpf_cfg_mpu6500))   # accel_fchoice_b = 0: filter used
        plan += [
            (INT_PIN_CFG, 0x00),                         # status cleared only by reading INT_STATUS
            (INT_ENABLE, INT_FIFO_OFLOW),                # FIFO overflow interrupt source enabled
            (USER_CTRL, 0x00),                           # FIFO off until streaming starts
            (FIFO_EN, 0x00),
        ]
        return plan

    def filters(self, model):
        """Hardware filter description for metadata."""
        if model.name == "MPU6500":
            g = DLPF_MPU6500_GYRO[self.dlpf_cfg]
            a = DLPF_MPU6500_ACCEL[self.accel_dlpf_cfg_mpu6500]
            return {"gyro": {"register": "CONFIG.DLPF_CFG", "value": self.dlpf_cfg, "bandwidth_hz": g[0],
                             "delay_ms": g[1]},
                    "accel": {"register": "ACCEL_CONFIG2.A_DLPF_CFG", "value": self.accel_dlpf_cfg_mpu6500,
                              "bandwidth_hz": a[0], "delay_ms": a[1]},
                    "source": "RM-MPU-9250A-00 rev 1.4 tables (fallback for MPU6500)"}
        row = DLPF_MPU6050[self.dlpf_cfg]
        return {"gyro": {"register": "CONFIG.DLPF_CFG", "value": self.dlpf_cfg, "bandwidth_hz": row["gyro"][0],
                         "delay_ms": row["gyro"][1]},
                "accel": {"register": "CONFIG.DLPF_CFG", "value": self.dlpf_cfg, "bandwidth_hz": row["accel"][0],
                          "delay_ms": row["accel"][1]},
                "source": "RM-MPU-6000A-00 rev 4.0 sec. 4.3"}


def parse_packets(data):
    """FIFO bytes (a multiple of 14) -> list of (ax, ay, az, temp, gx, gy, gz) signed counts."""
    if len(data) % PACKET_BYTES:
        raise ValueError(f"{len(data)} bytes is not a whole number of {PACKET_BYTES}-byte packets")
    return list(struct.iter_unpack(PACKET_FORMAT, bytes(data)))


@dataclass
class ConfigureResult:
    written: dict = field(default_factory=dict)
    readback: dict = field(default_factory=dict)
    mismatches: list = field(default_factory=list)
    gyro_user_offsets: list = field(default_factory=list)


class MPUDriver:
    """Register access on an smbus-like object (read_byte_data, write_byte_data, read_i2c_block_data)."""

    def __init__(self, bus, address=0x68, sleep=time.sleep):
        self.bus, self.address, self.sleep = bus, address, sleep
        self.model = None
        self.settings = None
        self.expected = {}

    # -- primitive access --
    def read(self, register):
        return self.bus.read_byte_data(self.address, register)

    def write(self, register, value):
        self.bus.write_byte_data(self.address, register, value)

    def read_block(self, register, length):
        return bytes(self.bus.read_i2c_block_data(self.address, register, length))

    # -- identity and state, read-only --
    def who_am_i(self):
        return self.read(WHO_AM_I)

    def identify(self, who_am_i=None):
        value = self.who_am_i() if who_am_i is None else who_am_i
        if value not in MODELS:
            raise SensorError(f"unknown sensor: WHO_AM_I {value:#04x} (known: "
                              + ", ".join(f"{k:#04x} {m.name}" for k, m in MODELS.items()) + ")")
        self.model = MODELS[value]
        return self.model

    def initial_state(self):
        """Registers read BEFORE any write: evidence of what the sensor did since its power-on."""
        registers = (WHO_AM_I, PWR_MGMT_1, PWR_MGMT_2, SMPLRT_DIV, CONFIG, GYRO_CONFIG, ACCEL_CONFIG, ACCEL_CONFIG2,
                     FIFO_EN, INT_ENABLE, USER_CTRL)
        return {REGISTER_NAMES[r]: self.read(r) for r in registers}

    def fingerprint(self):
        """Factory-trimmed registers (self-test and accelerometer offsets), read only. Tells two parts of the same
        model apart; it is not a serial number."""
        if self.model is None:
            return None
        values = [self.read(r) for r in self.model.fingerprint_registers]
        return {"registers": [f"{r:#04x}" for r in self.model.fingerprint_registers], "hex": bytes(values).hex()}

    # -- configuration --
    def configure(self, settings, model=None):
        """Device reset, then the register plan, then read-back of every written register."""
        model = model or self.model
        if model is None:
            raise SensorError("identify() the sensor before configure()")
        self.settings = settings
        self.write(PWR_MGMT_1, PWR_DEVICE_RESET)          # all registers to reset values: no user offsets left
        self.sleep(0.1)
        for _ in range(20):
            if not self.read(PWR_MGMT_1) & PWR_DEVICE_RESET:
                break
            self.sleep(0.01)
        else:
            raise SensorError("DEVICE_RESET did not clear")
        self.write(SIGNAL_PATH_RESET, 0x07)               # gyro, accel and temperature signal paths
        self.sleep(0.1)
        result = ConfigureResult()
        for register, value in settings.register_plan(model):
            self.write(register, value)
            result.written[REGISTER_NAMES[register]] = value
            if register == PWR_MGMT_1:
                self.sleep(0.05)                          # leave sleep, PLL start
        self.expected = {register: value for register, value in settings.register_plan(model)}
        result.readback = {REGISTER_NAMES[r]: self.read(r) for r in self.expected}
        result.mismatches = self.mismatches(result.readback)
        result.gyro_user_offsets = list(self.read_block(XG_OFFS_USR, 6))
        if any(result.gyro_user_offsets):
            result.mismatches.append(f"gyro user offset registers 0x13-0x18 not zero after reset: "
                                     f"{bytes(result.gyro_user_offsets).hex()}")
        return result

    def mismatches(self, readback=None):
        if readback is None:
            readback = {REGISTER_NAMES[r]: self.read(r) for r in self.expected}
        out = []
        for register, value in self.expected.items():
            name = REGISTER_NAMES[register]
            if readback[name] != value:
                out.append(f"{name} written {value:#04x}, read {readback[name]:#04x}")
        return out

    def streaming_expected(self):
        """Register values while the FIFO streams (the plan with FIFO_EN and USER_CTRL switched on)."""
        expected = dict(self.expected)
        expected[FIFO_EN] = self.settings.fifo_en_value
        expected[USER_CTRL] = USER_CTRL_FIFO_EN
        return expected

    def verify_streaming(self):
        """[] when every configured register still holds its value; otherwise the differences."""
        out = []
        for register, value in self.streaming_expected().items():
            got = self.read(register)
            if got != value:
                out.append(f"{REGISTER_NAMES[register]} expected {value:#04x}, read {got:#04x}")
        return out

    # -- FIFO --
    def start_fifo(self):
        self.write(FIFO_EN, self.settings.fifo_en_value)
        self.reset_fifo()

    def reset_fifo(self):
        """FIFO_RESET only acts while USER_CTRL.FIFO_EN = 0 ([RM6050] sec. 4.29)."""
        self.write(USER_CTRL, 0x00)
        self.write(USER_CTRL, USER_CTRL_FIFO_RESET)
        self.write(USER_CTRL, USER_CTRL_FIFO_EN)
        self.read(INT_STATUS)                             # clear an overflow flag from before the reset

    def stop_fifo(self):
        self.write(USER_CTRL, 0x00)
        self.write(FIFO_EN, 0x00)

    def int_status(self):
        return self.read(INT_STATUS)

    def fifo_count(self):
        high, low = self.read_block(FIFO_COUNT_H, 2)      # high byte first latches both
        return ((high << 8) | low) & self.model.fifo_count_mask

    def read_fifo(self, length):
        return self.read_block(FIFO_R_W, length)


def open_smbus(bus_number):
    """python3-smbus (apt). smbus2 0.5.0 crashed on this Pi (imu_odometry notes), so it is only a fallback."""
    try:
        from smbus import SMBus
    except ImportError:
        from smbus2 import SMBus
    return SMBus(bus_number)
