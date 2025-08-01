import socket
import serial
import time
import json
import os
import threading
import csv
from datetime import datetime
from status import generate_status
import dbus

HOST = "0.0.0.0"
PORT = 5051 

serial_lock = threading.Lock()

def get_device_id_from_dbus():
    try:
        session_bus = dbus.SessionBus()
        remote_object = session_bus.get_object("org.issd.bluesis.service", "/main")
        iface = dbus.Interface(remote_object, "org.issd.bluesis.interface")
        device_id = iface.getBluesisId()
        print("[D-Bus] Cihaz ID alındı: {}".format(device_id))
        return str(device_id)
    except Exception as e:
        print("[D-Bus] Hata oluştu: {}".format(e))
        return "Bilinmiyor"


def status_writer(ser, interval=30):
    print("[DEBUG] status_writer başlatıldı")

    while True:
        try:
            with serial_lock:
                status = generate_status(ser)

            device_id = get_device_id_from_dbus()
            status["device_id"] = device_id

            with open("status.json", "w") as f:
                json.dump(status, f, indent=4)

            print("[DEBUG] status.json güncellendi")
        except Exception as e:
            print("Status yazma hatası: {}".format(e))

        time.sleep(interval)

def send_sms_via_modem(phone_number, message_text, ser, serial_lock):
    print("[SERVER] SMS başlıyor... Numara: {}, Mesaj: '{}'".format(phone_number, message_text))
    def read_response(timeout=5):
        start_time = time.time()
        response = b""
        while time.time() - start_time < timeout:
            if ser.in_waiting:
                response += ser.read(ser.in_waiting)
                if b'OK' in response or b'ERROR' in response or b'>' in response or b'+CME ERROR:' in response or b'+CMS ERROR:' in response:
                    break
            time.sleep(0.05)
        return response.decode(errors="ignore").strip()

    try:
        with serial_lock:
            ser.write(b'AT+CMGF=1\r\n')
            time.sleep(0.1)
            response_cmgf = read_response()
            print("AT+CMGF=1 Yanıtı: {}".format(response_cmgf))
            if "ERROR" in response_cmgf:
                return "SMS_FAILED:Metin moduna gecilemedi:{}".format(response_cmgf)
            
            at_command_cmgs = 'AT+CMGS="{}"\r\n'.format(phone_number)
            ser.write(at_command_cmgs.encode())
            time.sleep(0.5)
            cmgs_prompt_response = read_response(timeout=5)
            print("Modem CMGS Prompt: '{}'".format(cmgs_prompt_response))
            if '>' not in cmgs_prompt_response:
                return "SMS_FAILED:Modem CMGS prompt bekleniyor"

            ser.write("{}\x1A".format(message_text).encode())
            print("Mesaj gönderiliyor...")
            time.sleep(1)
            final_response = read_response(timeout=20)
            print("SMS Gönderim Nihai Yanıtı: '{}'".format(final_response))

            if "OK" in final_response and "+CMGS:" in final_response:
                return "SMS_SUCCESS"
            elif "ERROR" in final_response:
                return "SMS_FAILED:{}".format(final_response)
            else:
                return "SMS_UNKNOWN_RESPONSE:{}".format(final_response)

    except Exception as e:
        print("SMS gönderme hatası: {}".format(e))
        return "SMS_FAILED:Internal_Error:{}".format(e)


def start_server(ser):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((HOST, PORT))
        s.listen()
        print("Sunucu çalışıyor. Port: {}".format(PORT))
        
        while True:
            conn, addr = s.accept()
            print("Bağlantı kuruldu: {}".format(addr))
            with conn:
                try:
                    conn.settimeout(20)
                    data = b""
                    while True:
                        try:
                            part = conn.recv(1024)
                            if not part:
                                break
                            data += part
                            if b"\n" in part:
                                break
                        except socket.timeout:
                            break
                    
                    if data:
                        gelen_komut = data.decode(errors="ignore").strip()
                        print("Gelen komut: {}".format(gelen_komut))

                        if gelen_komut == "GET":
                            if os.path.exists("status.json"):
                                with open("status.json", "r") as f:
                                    status_data = f.read()
                                conn.sendall((status_data + "\n").encode())
                            else:
                                conn.sendall(b'{"error": "status.json bulunamadi"}\n')

                        elif gelen_komut.startswith("SIM_PIN:"):
                            pin = gelen_komut.split(":", 1)[1]
                            at_komut = 'AT+CPIN="{}"'.format(pin)
                            with serial_lock:
                                ser.write((at_komut + "\r\n").encode())
                                time.sleep(0.5)
                                cevap = ser.read(ser.in_waiting or 100)
                            cevap_str = cevap.decode(errors="ignore").strip()
                            conn.sendall((cevap_str + "\n").encode())

                        elif gelen_komut.startswith("SIM_LOCK:"):
                            pin = gelen_komut.split(":", 1)[1]
                            at_komut = 'AT+CLCK="SC",1,"{}"'.format(pin)
                            with serial_lock:
                                ser.write((at_komut + "\r\n").encode())
                                time.sleep(0.5)
                                cevap = ser.read(ser.in_waiting or 100)
                            cevap_str = cevap.decode(errors="ignore").strip()
                            conn.sendall((cevap_str + "\n").encode())

                        elif gelen_komut.startswith("SIM_UNLOCK:"):
                            pin = gelen_komut.split(":", 1)[1]
                            at_komut = 'AT+CLCK="SC",0,"{}"'.format(pin)
                            with serial_lock:
                                ser.write((at_komut + "\r\n").encode())
                                time.sleep(0.5)
                                cevap = ser.read(ser.in_waiting or 100)
                            cevap_str = cevap.decode(errors="ignore").strip()
                            conn.sendall((cevap_str + "\n").encode())

                        elif gelen_komut.startswith("SEND_SMS:"):
                            parts = gelen_komut.split(":", 2)
                            if len(parts) == 3:
                                phone_number = parts[1]
                                message_text = parts[2]
                                
                                sms_result = send_sms_via_modem(phone_number, message_text, ser, serial_lock)
                                
                                conn.sendall("{}\n".format(sms_result).encode())
                                time.sleep(1)
                            else:
                                conn.sendall(b'SMS_FAILED:Gecersiz_format\n')
                                time.sleep(1)

                        else:
                            with serial_lock:
                                ser.write((gelen_komut + "\r\n").encode())
                                time.sleep(0.1)
                                cevap = ser.read(ser.in_waiting or 100)

                            cevap_str = cevap.decode(errors="ignore").strip()
                            conn.sendall((cevap_str + "\n").encode())

                except Exception as e:
                    print("İletişim hatası: {}".format(e))
                finally:
                    print("Bağlantı kapatıldı: {}".format(addr))


if __name__ == "__main__":
    ser = None
    try:
        ser = serial.Serial("/dev/ttyS1", baudrate=921600, timeout=1)
        print("Seri port bağlantısı kuruldu")
    except Exception as e:
        print("Seri port bağlantısı kurulamadı: {}".format(e))
        exit(1)
    
    try:
        status_update_thread = threading.Thread(target=status_writer ,args=(ser,))
        tcp_server_thread = threading.Thread(target = start_server, args=(ser,))

        status_update_thread.start()
        tcp_server_thread.start()

        status_update_thread.join()
        tcp_server_thread.join()

    except KeyboardInterrupt:
        print("Program sonlandırılıyor...")
    finally:
        if ser and ser.is_open:
            ser.close()