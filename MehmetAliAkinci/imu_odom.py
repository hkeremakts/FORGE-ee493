from smbus import SMBus
from collections import deque
from statistics import mean, pstdev
import struct, time, math, csv

ADDR, G, DT = 0x68, 9.80665, 0.01
WIN = 50                 # stationary window, samples (0.5 s)
ACC_STD, GYRO_STD = 0.008, 0.3      # g, deg/s
ACC_MAX, GYRO_MAX = 0.03, 1.0       # allowed window mean after bias

bus = SMBus(1)
bus.write_byte_data(ADDR, 0x6B, 0x01)   # wake up
bus.write_byte_data(ADDR, 0x1A, 0x03)   # low-pass ~44 Hz
time.sleep(0.1)

def read():
    d = bus.read_i2c_block_data(ADDR, 0x3B, 14)
    ax, ay, az, _, gx, gy, gz = struct.unpack('>7h', bytes(d))
    return ax/16384, ay/16384, az/16384, gx/131, gy/131, gz/131

print("Kalibrasyon: 5 sn dokunma...")
s = []
for _ in range(500):
    s.append(read())
    time.sleep(DT)
bax, bay, bgz = (mean(r[i] for r in s) for i in (0, 1, 5))

name = time.strftime("imu_%H%M%S.csv")
f = open(name, "w", newline="")
log = csv.writer(f)
log.writerow("t ax ay az gx gy gz x y vx vy yaw still".split())

x = y = vx = vy = yaw = 0.0
win = deque(maxlen=WIN)
n = 0
t0 = last = time.monotonic()
print("Basladi (Ctrl+C ile bitir), kayit:", name)
try:
    while True:
        r = read()
        now = time.monotonic()
        dt, last = now - last, now
        ax, ay, az, gx, gy, gz = r
        win.append(r)
        c = list(zip(*win))
        still = (len(win) == WIN
                 and all(pstdev(c[i]) < ACC_STD for i in (0, 1, 2))
                 and pstdev(c[5]) < GYRO_STD
                 and abs(mean(c[0]) - bax) < ACC_MAX
                 and abs(mean(c[1]) - bay) < ACC_MAX
                 and abs(mean(c[5]) - bgz) < GYRO_MAX)
        if still:
            vx = vy = 0.0                    # zero-velocity update
            bax += 0.02 * (mean(c[0]) - bax)  # refresh biases
            bay += 0.02 * (mean(c[1]) - bay)
            bgz += 0.02 * (mean(c[5]) - bgz)
        else:
            yaw += math.radians(gz - bgz) * dt
            fx, fy = (ax - bax) * G, (ay - bay) * G      # body frame
            wx = fx * math.cos(yaw) - fy * math.sin(yaw)  # start frame
            wy = fx * math.sin(yaw) + fy * math.cos(yaw)
            x += vx * dt + 0.5 * wx * dt * dt
            y += vy * dt + 0.5 * wy * dt * dt
            vx += wx * dt
            vy += wy * dt
        log.writerow([round(v, 5) for v in (now - t0, *r, x, y, vx, vy, math.degrees(yaw))] + [int(still)])
        n += 1
        if n % 20 == 0:
            print("x %6.2f  y %6.2f m | v %5.2f m/s | yaw %6.1f | %s"
                  % (x, y, math.hypot(vx, vy), math.degrees(yaw), "DURUYOR" if still else "hareket"))
        time.sleep(max(0.0, DT - (time.monotonic() - now)))
except KeyboardInterrupt:
    f.close()
    print("\nKaydedildi:", name)
