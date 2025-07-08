import socket
import serial
import time
import json
import os
import threading
import csv
from datetime import datetime
from status import generate_status

HOST = "0.0.0.0"
PORT = 5051 

serial_lock = threading.Lock()

def status_writer(ser, interval=10):
    print("[DEBUG] status_writer başlatıldı")
    while True:
        try:
            with serial_lock:
                status = generate_status(ser)
            
            with open("status.json","w") as f:
                json.dump(status,f,indent=4)
            print("Status json güncellendi")

            with open("status_log.csv","a",newline='') as csvfile:
                writer = csv.writer(csvfile)
                timestamp = datetime.now().strftime("%d/%m/%Y %H:%M:%S")

                for komut,cevap in status.items():
                    writer.writerow([timestamp, komut, cevap])
            
        except Exception as e:
            print("Status yazma hatası: {}".format(e))
        
        time.sleep(interval)

def start_server(ser):
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        s.bind((HOST, PORT))
        s.listen()
        print("Sunucu çalışıyor. Port: {}".format(PORT))
        
        while True:
            conn, addr = s.accept()
            with conn:
                print("Bağlantı kuruldu: {}".format(addr))

                try:
                    if os.path.exists("status.json"):
                        with open("status.json", "r") as f:
                            status_data = f.read()
                        conn.sendall((status_data + "\n").encode())
                    else:
                        conn.sendall(b'{"error": "status.json bulunamadi"}\n')
                except Exception as e:
                    print("Status gönderme hatası: {}".format(e))

                try:
                    while True:
                        data = conn.recv(1024)
                        if not data:
                            break
                        
                        gelen_komut = data.decode(errors="ignore").strip()
                        print("Gelen komut: {}".format(gelen_komut))

                        with serial_lock:
                            ser.write((gelen_komut + "\r\n").encode())
                            time.sleep(0.1)
                            cevap = ser.read(ser.in_waiting or 100)
                        
                        cevap_str = cevap.decode(errors="ignore").strip()
                        conn.sendall((cevap_str + "\n").encode())
                        
                except Exception as e:
                    print("İletişim hatası: {}".format(e))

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