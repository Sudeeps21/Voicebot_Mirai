# CCR Voice Assistant - Raspberry Pi Deployment Guide

## 1. Prerequisites
Ensure you have **ROS 2** installed on your Raspberry Pi (Humble or Jazzy recommended).

## 2. Installation
1.  Copy this `ccr_intelligence` folder into your ROS 2 workspace `src` folder.
    ```text
    ~/ros2_ws/src/ccr_intelligence
    ```

2.  Install System Dependencies:
    ```bash
    sudo apt-get update
    sudo apt-get install python3-pip python3-numpy portaudio19-dev libespeak-dev
    ```

3.  Install Python Dependencies:
    ```bash
    pip3 install -r src/ccr_intelligence/requirements.txt
    ```

## 3. Build
From your workspace root (`~/ros2_ws`):
```bash
colcon build --symlink-install
source install/setup.bash
```

## 4. Run
### Option A: One Command (if launch file works)
```bash
ros2 launch ccr_intelligence voice_assistant.launch.py
```

### Option B: 4-Terminal Mode (Best for Debugging)
Open 4 terminals, verify `source install/setup.bash` in each:
1.  `ros2 run ccr_intelligence brain_node`
2.  `ros2 run ccr_intelligence voice_command_node`
3.  `ros2 run ccr_intelligence speech_node`
4.  `ros2 run ccr_intelligence chat_node`

## 5. Configuration
*   **API Key**: Ensure `GROQ_API_KEY` is set in your environment variables.
    ```bash
    export GROQ_API_KEY="your_key_here"
    ```
*   **Microphone**: If using a USB mic, ensure it is selected as default in `raspi-config` or system settings.

## 6. Troubleshooting
*   **"Model not found"**: The code is patched to look in `src/ccr_intelligence/models`. Ensure the `models` folder exists in the package.
*   **"Audio device error"**: Check `aplay -l` and `arecord -l`.
