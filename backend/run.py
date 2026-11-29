import os
from app import create_app
app = create_app()

if __name__ == '__main__':
    # The Werkzeug debugger allows code execution; enable only locally with FLASK_DEBUG=1.
    app.run(debug=os.getenv('FLASK_DEBUG') == '1', port=5000)
