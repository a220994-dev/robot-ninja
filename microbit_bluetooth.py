# Robot Ninja - micro:bit MakeCode Python (Bluetooth UART + WuKong Smooth Walk)
# Copy and paste this into the Python tab in MakeCode (https://makecode.microbit.org).
#
# Required MakeCode Extensions:
# 1. Remove Obloq (and radio) if present.
# 2. Add "Bluetooth" (built-in) and "wukong" (elecfreaks/pxt-wukong).
# 3. Click the gear icon (Project Settings) -> Bluetooth -> "No Pairing Required".
#
# WuKong Servo Wiring:
# - S0: LL (Left leg tilt,   180-degree positional servo)
# - S1: LF (Left foot wheel, 360-degree continuous servo)
# - S2: RL (Right leg tilt,  180-degree positional servo)
# - S3: RF (Right foot wheel, 360-degree continuous servo)
LL_SERVO = wuKong.ServoList.S0
LF_SERVO = wuKong.ServoList.S1
RL_SERVO = wuKong.ServoList.S2
RF_SERVO = wuKong.ServoList.S3

# --- Calibration (adjust to match your Robot Ninja build) ---
# Foot tilt angles (0 to 180 degrees)
LEFT_STAND = 90
RIGHT_STAND = 90
LEFT_ROLL = 180
RIGHT_ROLL = 0

# Foot tilt angles used while stepping (maximum tilt: 180 / 0)
LEFT_STEP_TILT = 180
RIGHT_STEP_TILT = 0

# Smooth leg-tilt speed (increase FOOT_STEP_DELAY_MS to move legs even slower)
FOOT_STEP_DEG = 2
FOOT_STEP_DELAY_MS = 18

# Human-walk step timing (milliseconds)
TILT_PAUSE_MS = 250   # Short settle pause after tilting up / putting down
STEP_TIME_MS = 320    # How long the wheel rotates on each step

# Continuous wheel neutral stop values (tweak to 89 or 91 if a wheel creeps)
LEFT_STOP = 90
RIGHT_STOP = 90

# Driving speed (0 to 90; lower = slower)
SPEED = 28

# Wheel directions (flip between 1 and -1 if a wheel spins the wrong way)
LEFT_DIR = -1
RIGHT_DIR = 1

cur_left_angle = LEFT_STAND
cur_right_angle = RIGHT_STAND


def clamp_angle(angle: number):
    if angle < 0:
        return 0
    if angle > 180:
        return 180
    return angle


def set_feet(left_angle: number, right_angle: number):
    wuKong.set_servo_angle(
        wuKong.ServoTypeList._180, LL_SERVO, clamp_angle(left_angle)
    )
    wuKong.set_servo_angle(
        wuKong.ServoTypeList._180, RL_SERVO, clamp_angle(right_angle)
    )


def move_feet_smooth(target_left: number, target_right: number):
    global cur_left_angle, cur_right_angle
    target_left = clamp_angle(target_left)
    target_right = clamp_angle(target_right)
    while cur_left_angle != target_left or cur_right_angle != target_right:
        if cur_left_angle < target_left:
            cur_left_angle += FOOT_STEP_DEG
            if cur_left_angle > target_left:
                cur_left_angle = target_left
        elif cur_left_angle > target_left:
            cur_left_angle -= FOOT_STEP_DEG
            if cur_left_angle < target_left:
                cur_left_angle = target_left

        if cur_right_angle < target_right:
            cur_right_angle += FOOT_STEP_DEG
            if cur_right_angle > target_right:
                cur_right_angle = target_right
        elif cur_right_angle > target_right:
            cur_right_angle -= FOOT_STEP_DEG
            if cur_right_angle < target_right:
                cur_right_angle = target_right

        set_feet(cur_left_angle, cur_right_angle)
        basic.pause(FOOT_STEP_DELAY_MS)


def set_left_wheel(speed: number):
    left_val = clamp_angle(LEFT_STOP + speed * LEFT_DIR)
    wuKong.set_servo_angle(
        wuKong.ServoTypeList._180, LF_SERVO, left_val
    )


def set_right_wheel(speed: number):
    right_val = clamp_angle(RIGHT_STOP + speed * RIGHT_DIR)
    wuKong.set_servo_angle(
        wuKong.ServoTypeList._180, RF_SERVO, right_val
    )


def set_wheels(left_speed: number, right_speed: number):
    set_left_wheel(left_speed)
    set_right_wheel(right_speed)


def stop_wheels():
    set_wheels(0, 0)


def put_down_leg():
    global in_roll_pose
    stop_wheels()
    move_feet_smooth(LEFT_STAND, RIGHT_STAND)
    in_roll_pose = False


def tilt_leg():
    global in_roll_pose
    stop_wheels()
    move_feet_smooth(LEFT_ROLL, RIGHT_ROLL)
    in_roll_pose = True


def step_left_leg(rf_speed: number, active_cmd: str):
    # 1. Slowly tilt LL (S0) up (weight shifts onto right foot)
    stop_wheels()
    move_feet_smooth(LEFT_STEP_TILT, RIGHT_STAND)
    basic.pause(TILT_PAUSE_MS)
    # 2. Rotate RF (S3) — the weighted right wheel (skip if STOP was pressed)
    if command == active_cmd:
        set_right_wheel(rf_speed)
        basic.pause(STEP_TIME_MS)
        set_right_wheel(0)
    # 3. Slowly put LL (S0) back down
    move_feet_smooth(LEFT_STAND, RIGHT_STAND)
    basic.pause(TILT_PAUSE_MS)


def step_right_leg(lf_speed: number, active_cmd: str):
    # 1. Slowly tilt RL (S2) up (weight shifts onto left foot)
    stop_wheels()
    move_feet_smooth(LEFT_STAND, RIGHT_STEP_TILT)
    basic.pause(TILT_PAUSE_MS)
    # 2. Rotate LF (S1) — the weighted left wheel (skip if STOP was pressed)
    if command == active_cmd:
        set_left_wheel(lf_speed)
        basic.pause(STEP_TIME_MS)
        set_left_wheel(0)
    # 3. Slowly put RL (S2) back down
    move_feet_smooth(LEFT_STAND, RIGHT_STAND)
    basic.pause(TILT_PAUSE_MS)


def take_next_step(left_speed: number, right_speed: number, active_cmd: str):
    # Alternate between tilting LL (drives RF) and tilting RL (drives LF)
    global next_leg
    if next_leg == 0:
        step_left_leg(right_speed, active_cmd)
        next_leg = 1
    else:
        step_right_leg(left_speed, active_cmd)
        next_leg = 0


def ninja_dance():
    # Slow waddle tilt left and right
    stop_wheels()
    for index in range(3):
        if command != "DANCE":
            put_down_leg()
            return
        move_feet_smooth(LEFT_STAND + 40, RIGHT_STAND + 40)
        basic.pause(200)
        if command != "DANCE":
            put_down_leg()
            return
        move_feet_smooth(LEFT_STAND - 40, RIGHT_STAND - 40)
        basic.pause(200)

    # Fun spin-step left and right
    if command == "DANCE":
        step_left_leg(SPEED, "DANCE")
    if command == "DANCE":
        step_right_leg(0 - SPEED, "DANCE")
    if command == "DANCE":
        step_left_leg(0 - SPEED, "DANCE")
    if command == "DANCE":
        step_right_leg(SPEED, "DANCE")

    put_down_leg()


def is_valid(c: str):
    return (
        c == "F"
        or c == "B"
        or c == "L"
        or c == "R"
        or c == "S"
        or c == "TILT"
        or c == "STAND"
        or c == "DANCE"
    )


def on_bluetooth_connected():
    basic.show_icon(IconNames.YES)
    bluetooth.uart_write_line("CONNECTED")
bluetooth.on_bluetooth_connected(on_bluetooth_connected)


def on_bluetooth_disconnected():
    global command
    command = "STAND"
    stop_wheels()
    basic.show_icon(IconNames.NO)
bluetooth.on_bluetooth_disconnected(on_bluetooth_disconnected)


def on_uart_data_received():
    global command
    data = bluetooth.uart_read_until(serial.delimiters(Delimiters.NEW_LINE))
    if data == "PING":
        bluetooth.uart_write_line("CONNECTED")
    elif data.substr(0, 4) == "MSG:":
        basic.show_string(data.substr(4, len(data) - 4))
        bluetooth.uart_write_line("MSG_OK")
    elif is_valid(data):
        command = data
        if command == "TILT":
            basic.show_string("T")
        elif command == "STAND":
            basic.show_string("P")
        else:
            basic.show_string(command.char_at(0))
        bluetooth.uart_write_line("OK:" + command)
    else:
        command = "S"
        basic.show_string("S")
        bluetooth.uart_write_line("STOP")
bluetooth.on_uart_data_received(
    serial.delimiters(Delimiters.NEW_LINE), on_uart_data_received
)


def on_button_pressed_a():
    # Toggle between put down leg and tilt leg for quick testing
    global command
    if in_roll_pose:
        command = "STAND"
    else:
        command = "TILT"
input.on_button_pressed(Button.A, on_button_pressed_a)


def on_button_pressed_b():
    basic.show_string(command)
input.on_button_pressed(Button.B, on_button_pressed_b)


command = "S"
last_command = "S"
in_roll_pose = False
next_leg = 0

bluetooth.start_uart_service()
set_feet(LEFT_STAND, RIGHT_STAND)
stop_wheels()
basic.show_icon(IconNames.SQUARE)


def on_forever():
    global command, last_command
    if command == "F":
        take_next_step(SPEED, SPEED, "F")
        last_command = "F"
    elif command == "B":
        take_next_step(0 - SPEED, 0 - SPEED, "B")
        last_command = "B"
    elif command == "L":
        take_next_step(0 - SPEED, SPEED, "L")
        last_command = "L"
    elif command == "R":
        take_next_step(SPEED, 0 - SPEED, "R")
        last_command = "R"
    elif command == "DANCE":
        ninja_dance()
        command = "S"
        last_command = "S"
        basic.show_string("S")
    elif command != last_command:
        if command == "TILT":
            tilt_leg()
        elif command == "STAND":
            put_down_leg()
        else:
            stop_wheels()
        last_command = command
    basic.pause(20)
basic.forever(on_forever)
