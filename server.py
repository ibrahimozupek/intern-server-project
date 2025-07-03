import socket
import serial
import time

HOST = "0.0.0.0"
PORT = 5051 

try:
    ser = serial.Serial("/dev/ttyS1", baudrate=921600,timeout=1)
except Exception as e:
    print("Seri port baglantisi kurulamadi: {}".format(e))
    exit(1)

def start_server():
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        s.bind((HOST, PORT))
        s.listen()
        print("Sunucu calisiyor. Port: {}".format(PORT))
        
        while True:
            conn, addr = s.accept()
            with conn:
                print("Baglanti kuruldu: {}".format(addr))
                try:
                    while True:
                        data = conn.recv(1024)
                        if not data:
                            print("Baglanti kesildi.")
                            break
                        gelen_komut= data.decode(errors="ignore").strip()
                        print("Gelen veri: {}".format(gelen_komut))

                        ser.write((gelen_komut + "\r\n").encode())
                        
                        time.sleep(0.1)

                        cevap = ser.read(ser.in_waiting or 100)
                        cevap_str = cevap.decode(errors="ignore").strip()
                        print("Cevap: {}".format(cevap))

                        conn.sendall((cevap_str + "\n").encode())
                        
                except Exception as e:
                    print(" Iletisim Hatasi: {}".format(e))

if __name__ == "__main__":
    start_server()
