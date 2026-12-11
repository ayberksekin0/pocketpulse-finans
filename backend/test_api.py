"""
Tüm backend testlerini çalıştırır.

Proje kök klasöründen:
    backend/venv/bin/python backend/test_api.py

Testler backend/tests/ klasöründedir ve geçici bir veritabanı kullanır;
gerçek pocketpulse.db dosyanız etkilenmez.
"""
import os
import sys

import pytest

if __name__ == "__main__":
    tests_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tests")
    sys.exit(pytest.main([tests_dir, "-v"] + sys.argv[1:]))
