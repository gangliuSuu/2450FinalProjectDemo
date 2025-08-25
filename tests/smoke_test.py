from mhims.main import init_db, add_patient, list_patients, verify_user
def test_basic():
    init_db()
    assert verify_user('admin','admin123')
    assert verify_user('drsmith','doctor123')
    add_patient('Alice','1990-01-01','Note',2)
    rows = list_patients({'id':2,'username':'drsmith','role':'doctor'})
    assert any(r[1]=='Alice' for r in rows)
if __name__=='__main__':
    test_basic(); print('OK')
