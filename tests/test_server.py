import pytest

from kern.instellingen import InstellingFout
from server import veilig_adres


def test_alleen_deze_computer():
    assert veilig_adres("127.0.0.1") == "127.0.0.1"
    for adres in ["0.0.0.0", "192.168.1.10", "::", "onzin"]:
        with pytest.raises(InstellingFout):
            veilig_adres(adres)
