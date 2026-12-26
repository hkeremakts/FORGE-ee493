"""Optional direct-controller ROS transport; blocked locally by Humble Python ABI.
Not a substitute for the future webots_ros2_driver launch integration.
"""
import json
import rclpy
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Imu, Image
from geometry_msgs.msg import PoseStamped
from std_msgs.msg import String
from rosgraph_msgs.msg import Clock

class SensorBridge:
    def __init__(self):
        rclpy.init()
        self.node=rclpy.create_node('raptor_sensor_bridge')
        self.imu=self.node.create_publisher(Imu,'/raptor/imu',qos_profile_sensor_data)
        self.image=self.node.create_publisher(Image,'/raptor/camera/image_raw',qos_profile_sensor_data)
        self.ranges=self.node.create_publisher(String,'/raptor/uwb/ranges',10)
        self.pose=self.node.create_publisher(PoseStamped,'/raptor/pose_est',10)
        self.health=self.node.create_publisher(String,'/raptor/health',10)
        self.mission=self.node.create_publisher(String,'/raptor/mission_state',10)
        self.clock=self.node.create_publisher(Clock,'/clock',10)
    def publish(self,record,camera):
        import math
        t=record['stamp']; sec=int(t); nano=int((t-sec)*1e9)
        clock=Clock(); clock.clock.sec=sec; clock.clock.nanosec=nano; self.clock.publish(clock)
        imu=Imu(); imu.header.stamp=clock.clock; imu.header.frame_id='base_link'; imu.orientation_covariance[0]=-1.
        for vector,values in [(imu.linear_acceleration,record['imu']['acceleration']),(imu.angular_velocity,record['imu']['angular_velocity'])]: vector.x,vector.y,vector.z=values
        self.imu.publish(imu)
        image=Image(); image.header.stamp=clock.clock; image.header.frame_id='camera_optical'; image.width=camera.getWidth(); image.height=camera.getHeight(); image.encoding='bgra8'; image.step=image.width*4; image.data=bytes(camera.getImage()); self.image.publish(image)
        for packet in record['uwb']: self.ranges.publish(String(data=json.dumps(packet)))
        pose=PoseStamped(); pose.header.stamp=clock.clock; pose.header.frame_id='odom'; pose.pose.position.x,pose.pose.position.y,yaw=record['pose_est']; pose.pose.orientation.z=math.sin(yaw/2); pose.pose.orientation.w=math.cos(yaw/2); self.pose.publish(pose)
        self.health.publish(String(data=json.dumps({'stamp':t,'localization':'KNOWN_START_ODOMETRY','fusion':False})))
        self.mission.publish(String(data=record['state'])); rclpy.spin_once(self.node,timeout_sec=0)
    def close(self): self.node.destroy_node(); rclpy.shutdown()
