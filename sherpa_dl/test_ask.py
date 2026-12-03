import socket, time
s = socket.socket()
s.settimeout(10)
s.connect(("127.0.0.1", 8899))
req = b"POST /api/ask HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\nContent-Length: 13\r\n\r\n{\"text\":\"hi\"}"
s.send(req)
time.sleep(2)
s.setblocking(False)
try:
    data = s.recv(4096)
    if data:
        print("response:", data[:200])
    else:
        print("connection closed")
except Exception as e:
    print("error:", e)
s.close()
