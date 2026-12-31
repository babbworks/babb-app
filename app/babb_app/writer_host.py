"""Stream's server, run for a station: no web page, and it says when the port
is its own. Run by path: writer_host.py <app dir> <workspace> <port> <fd>"""
import os
import pathlib
import sys


def main():
    app_dir, workspace, port, ready = sys.argv[1:]
    # only Stream's modules from here, none of ours by the same name
    sys.path[0] = app_dir
    import server

    # Stream's page carries the access token and is served to anyone who
    # can reach the port
    server.render_page = lambda *args: "This station's Writer has no page."

    class Announced(server.ThreadingHTTPServer):
        def server_activate(self):
            super().server_activate()
            os.write(int(ready), b"ready")
            os.close(int(ready))

    server.ThreadingHTTPServer = Announced
    pathlib.Path(workspace).mkdir(parents=True, exist_ok=True)
    server.serve(workspace, int(port))


if __name__ == "__main__":
    main()
