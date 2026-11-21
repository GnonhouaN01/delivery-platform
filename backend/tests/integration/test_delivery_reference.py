def test_reference_is_generated_by_the_database(db_session, create_delivery):
    first = create_delivery()
    second = create_delivery()
    db_session.refresh(first)
    db_session.refresh(second)

    assert first.reference == f"LIV-{first.id:06d}"
    assert second.reference == f"LIV-{second.id:06d}"
    assert first.reference != second.reference