from urllib.parse import urlparse
import socket
import sys
import ssl
#sockets to talk with other computers
class URL:
    def __init__(self,ur):
        self.url = urlparse(ur)
        assert self.url.scheme in ["http", "https"]
        if self.url.port:
            self.port = self.url.port
        elif self.url.scheme == "http":
            self.port = 80
        else:
            self.port = 443
    
    def __str__(self):
        port_part = ":" + str(self.port)

        if self.url.scheme == "https" and self.port == 443:
            port_part = ""
        if self.url.scheme == "http" and self.port == 80:
            port_part = ""

        path = self.path if hasattr(self, "path") else (self.url.path or "/")

        return (
            self.url.scheme
            + "://"
            + self.url.hostname
            + port_part
            + path
        )
    def request(self, payload=None):
        s = socket.socket(
            family=socket.AF_INET,
            type=socket.SOCK_STREAM,
            proto=socket.IPPROTO_TCP,
        )
        s.connect((self.url.hostname, self.port))

        if self.url.scheme == "https":
            ctx = ssl.create_default_context()
            s = ctx.wrap_socket(s, server_hostname=self.url.hostname)

        method = "POST" if payload else "GET"

        path = self.url.path or "/"
        if self.url.query:
            path += "?" + self.url.query

        request = "{} {} HTTP/1.0\r\n".format(method, path)
        request += "Host: {}\r\n".format(self.url.hostname)

        if payload:
            length = len(payload.encode("utf8"))
            request += "Content-Length: {}\r\n".format(length)

        request += "\r\n"

        if payload:
            request += payload

        s.send(request.encode("utf8"))

        response = s.makefile("r", encoding="utf8", newline="\r\n")

        statusline = response.readline()
        version, status, explanation = statusline.split(" ", 2)

        headers = {}
        while True:
            line = response.readline()
            if line == "\r\n":
                break
            header, value = line.split(":", 1)
            headers[header.casefold()] = value.strip()

        if status.startswith("3") and "location" in headers:
            response.close()
            s.close()
            return self.resolve(headers["location"]).request(payload)


        self.path = path

        body = response.read()

        response.close()
        s.close()

        return body
    def resolve(self, url):
        if "://" in url:
            return URL(url)

        if url.startswith("//"):
            return URL(self.url.scheme + ":" + url)

        if url.startswith("/"):
            return URL(
                self.url.scheme +
                "://" +
                self.url.hostname +
                url
            )

        dir = self.url.path.rsplit("/", 1)[0]

        while url.startswith("../"):
            url = url[3:]
            if "/" in dir:
                dir = dir.rsplit("/", 1)[0]

        return URL(
            self.url.scheme +
            "://" +
            self.url.hostname +
            dir +
            "/" +
            url
        )

  

            









        
