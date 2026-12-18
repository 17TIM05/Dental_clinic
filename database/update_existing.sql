BEGIN;
CREATE OR REPLACE PROCEDURE cancel_clinic_appointment(
    IN p_appointment_id integer, IN p_admin_id integer, INOUT p_cancelled boolean)
LANGUAGE plpgsql AS $$
BEGIN
    UPDATE appointments SET status_id = (SELECT id FROM appointment_statuses WHERE name = 'Отменена'),
        cancelled_by_admin_id = p_admin_id
    WHERE id = p_appointment_id AND status_id = (SELECT id FROM appointment_statuses WHERE name = 'Ожидает');
    p_cancelled := FOUND;
    IF NOT p_cancelled THEN RETURN; END IF;
    UPDATE timeslots SET status = 'свободен'
    WHERE id IN (SELECT slot_id FROM appointment_slots WHERE appointment_id = p_appointment_id);
    DELETE FROM appointment_slots WHERE appointment_id = p_appointment_id;
END;
$$;
COMMIT;
