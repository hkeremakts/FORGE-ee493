# Figure captions

All pictures come from the Webots R2025a simulation. The anchor coordinates of the test area are provisional.
Recreate: `python scripts/presentation.py`, then `python scripts/dashboard_shot.py`.

| File | Caption |
|---|---|
| `01_Arena_Overview.png` | Simulated RAPTOR test area with four UWB anchors (A1-A4), static obstacles, the red target and the robot in its safe zone. Anchor geometry is provisional. |
| `01b_Mission_Arena_Overview.png` | Simulated 10 m x 10 m mission arena with four corner anchors, waypoints, obstacles and the safe zone. |
| `02_Arena_Top_View.png` | Top view of the simulated test area with a 0.5 m grid, coordinate axes, anchors and waypoints. |
| `03_RAPTOR_Front_View.png` | Front view of the simulated RAPTOR robot with its forward-facing camera mast. |
| `04_RAPTOR_Perspective.png` | Simulated RAPTOR differential-drive robot: two-plate chassis, drive wheels, electronics and sensor mast. |
| `05_RAPTOR_Sensor_Placement.png` | Sensor placement on the simulated robot. The camera optical centre is 0.250 m above the floor. The IMU position is not final. |
| `06_UWB_Anchor_Layout.png` | UWB anchor layout with the four measured side lengths. The four lengths do not fix the shape; an isosceles trapezoid is assumed. |
| `07_Onboard_Camera_View.png` | Frame of the simulated onboard camera (640 x 480, 62.2 degree horizontal field of view, nominal IMX219 values). |
| `08_UWB_Ranging_Visualization.png` | True three-dimensional distances between tag T2 and the four anchors in the simulation. |
| `09_Localization_Trajectories.png` | Simulated run (scenario T09): true tag trajectory, UWB-only, IMU-only and fused estimates, and position error over time. Simulation result, not a hardware measurement. |
| `10_Fault_Injection_Demonstration.png` | Fault injection in the simulation: +0.30 m range bias on A1 and a disabled link to A3. |
| `11_Simulation_Dashboard.png` | Control page of the simulation during scenario T13 (A1 range bias): map, live camera, estimates and sensor status. |
