# gunicorn -c deploy/gunicorn.conf.py config.wsgi
bind = "127.0.0.1:8001"
workers = 3
timeout = 60
accesslog = "-"
errorlog = "-"
