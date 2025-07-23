import serial
import time
from commands import AT_COMMANDS

def send_command(ser, command, timeout=2):
    try:
        ser.flushInput()
        ser.flushOutput()
        ser.write((command + ("\r\n")).encode())
        
        start_time = time.time()
        response = b""
        
        while time.time() - start_time < timeout:
            if ser.in_waiting > 0:
                response += ser.read(ser.in_waiting)
                time.sleep(0.1)
            else:
                time.sleep(0.1)
        
        decoded = response.decode(errors="ignore").strip()

        if decoded.endswith("OK"):
            lines =decoded.strip().splitlines()
            if lines and lines[-1] == "OK":
                lines = lines[:-1]
            decoded = "\n".join(lines).strip()
        
        return decoded
        
    except Exception as e:
        return "HATA: {}".format(e)

def generate_status(ser_obj,device_id=None):
    status = {}
    try:
        for label,command in AT_COMMANDS.items():
            response = send_command(ser_obj, command)
            status[label] = response
    except Exception as e:
        status["Error"] = "AT komutları çalıştırılamadı: {}".format(e)
    
    if device_id:
        status["device_id"] = device_id
    return status