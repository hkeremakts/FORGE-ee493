"""File names, CSV columns, format versions and unit conversion shared by the recorder and the analysis tools.

Standard library only, so that the analysis tools run on the Pi and on the PC without the sensor stack.
"""
import math

DATA_FORMAT_VERSION = "raptor-imu-raw-csv/1.0"
METADATA_FORMAT_VERSION = "raptor-imu-metadata/1.0"
SUMMARY_FORMAT_VERSION = "raptor-imu-summary/1.0"
EVENTS_FORMAT_VERSION = "raptor-imu-events/1.0 (JSON Lines)"

CSV_NAME = "imu_raw.csv"
METADATA_NAME = "metadata.json"
SUMMARY_NAME = "summary.json"
EVENTS_NAME = "events.log"
LOG_NAME = "recorder.log"
CHECKSUMS_NAME = "checksums.sha256"
DATASET_FILES = (CSV_NAME, METADATA_NAME, SUMMARY_NAME, EVENTS_NAME, LOG_NAME)

CSV_HEADER = ("sample_id", "t_nominal_ns", "t_host_read_ns",
              "raw_ax", "raw_ay", "raw_az", "raw_gx", "raw_gy", "raw_gz", "raw_temp",
              "ax_m_s2", "ay_m_s2", "az_m_s2", "gx_rad_s", "gy_rad_s", "gz_rad_s", "temperature_c")
RAW_COLUMNS = ("raw_ax", "raw_ay", "raw_az", "raw_gx", "raw_gy", "raw_gz", "raw_temp")
SI_COLUMNS = ("ax_m_s2", "ay_m_s2", "az_m_s2", "gx_rad_s", "gy_rad_s", "gz_rad_s", "temperature_c")

STANDARD_GRAVITY = 9.80665          # m/s^2 per g (ISO 80000-3); the datasheet sensitivity is per g
DEG_TO_RAD = math.pi / 180.0
ACCEL_DECIMALS, GYRO_DECIMALS, TEMP_DECIMALS = 7, 9, 4

TIMESTAMP_CONVENTION = {
    "t_nominal_ns": (
        "Sensor sample index on the sensor's own clock times the NOMINAL period (1e9 / nominal rate). "
        "0 for the first sample of the recording. Inside one FIFO segment consecutive samples differ by exactly "
        "one period. After a gap (FIFO overflow, FIFO reset, sensor reset) the index jumps by the ESTIMATED number "
        "of lost samples, derived from host time; that jump has an uncertainty of about +-1 sample and the gaps "
        "are listed in summary.json. The sensor clock is not exactly nominal: compare with the effective rate."),
    "t_host_read_ns": (
        "CLOCK_MONOTONIC of the Raspberry Pi (Python time.monotonic_ns) at the END of the I2C block read that "
        "returned this sample from the FIFO. It is a READ time, not the sampling instant: a sample waits in the "
        "FIFO for up to one poll interval plus the I2C transfer, and samples read in the same block share the "
        "same value. It never decreases. It is not wall-clock time: metadata.json and events.log (kind "
        "'clock_anchor') pair it with CLOCK_REALTIME."),
    "sampling_instant": (
        "The MPU has no hardware sample timestamp. The sampling instant is unknown to better than one sample "
        "period relative to the host clock; in addition, the outputs lag the physical input by the digital "
        "low-pass filter delay given in metadata.json (sensor.filters)."),
}


class Scales:
    """Raw count -> SI factors for one recording (taken from the read-back full-scale selections)."""

    def __init__(self, accel_lsb_per_g, gyro_lsb_per_dps, temp_lsb_per_c, temp_offset_c):
        self.accel_lsb_per_g = float(accel_lsb_per_g)
        self.gyro_lsb_per_dps = float(gyro_lsb_per_dps)
        self.temp_lsb_per_c = float(temp_lsb_per_c)
        self.temp_offset_c = float(temp_offset_c)
        self.accel = STANDARD_GRAVITY / self.accel_lsb_per_g
        self.gyro = DEG_TO_RAD / self.gyro_lsb_per_dps

    @classmethod
    def from_metadata(cls, metadata):
        s = metadata["units"]
        return cls(s["accel_lsb_per_g"], s["gyro_lsb_per_dps"], s["temp_lsb_per_c"], s["temp_offset_c"])

    def as_dict(self):
        return {
            "accel_lsb_per_g": self.accel_lsb_per_g, "gyro_lsb_per_dps": self.gyro_lsb_per_dps,
            "temp_lsb_per_c": self.temp_lsb_per_c, "temp_offset_c": self.temp_offset_c,
            "standard_gravity_m_s2": STANDARD_GRAVITY,
            "accel_m_s2_per_count": self.accel, "gyro_rad_s_per_count": self.gyro,
            "formulas": {
                "a_m_s2": "raw_a / accel_lsb_per_g * 9.80665",
                "w_rad_s": "raw_g / gyro_lsb_per_dps * pi / 180",
                "temperature_c": "raw_temp / temp_lsb_per_c + temp_offset_c",
            },
            "decimals": {"accel": ACCEL_DECIMALS, "gyro": GYRO_DECIMALS, "temperature": TEMP_DECIMALS},
            "derived_columns_note": "SI columns are rounded conversions of the raw columns; analyses that need "
                                    "full precision should start from the raw columns.",
        }

    def temperature_c(self, raw):
        return raw / self.temp_lsb_per_c + self.temp_offset_c

    def line(self, sample_id, t_nominal_ns, t_host_ns, ax, ay, az, temp, gx, gy, gz):
        """One CSV line. Packet order is ax, ay, az, temp, gx, gy, gz; the CSV puts temperature last."""
        a, g = self.accel, self.gyro
        return (f"{sample_id},{t_nominal_ns},{t_host_ns},{ax},{ay},{az},{gx},{gy},{gz},{temp},"
                f"{ax * a:.7f},{ay * a:.7f},{az * a:.7f},{gx * g:.9f},{gy * g:.9f},{gz * g:.9f},"
                f"{temp / self.temp_lsb_per_c + self.temp_offset_c:.4f}\n")


def duration_label(seconds):
    seconds = int(round(seconds))
    if seconds % 3600 == 0:
        return f"{seconds // 3600}H"
    if seconds % 60 == 0:
        return f"{seconds // 60}M"
    return f"{seconds}S"
