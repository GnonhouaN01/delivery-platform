-- Run as the owner of the business tables after Alembic. Audit ACLs are in Alembic.
BEGIN;
GRANT SELECT ON public.roles TO fleet_api;
GRANT SELECT, INSERT, UPDATE ON
    public.users, public.drivers, public.vehicles, public.customers, public.addresses,
    public.deliveries, public.assignments, public.refresh_tokens, public.notifications
    TO fleet_api;
GRANT SELECT, INSERT ON public.delivery_status_history, public.delivery_proofs, public.gps_locations
    TO fleet_api;
GRANT USAGE ON SEQUENCE
    public.users_id_seq, public.drivers_id_seq, public.vehicles_id_seq,
    public.customers_id_seq, public.addresses_id_seq, public.deliveries_id_seq,
    public.assignments_id_seq, public.refresh_tokens_id_seq, public.notifications_id_seq,
    public.delivery_status_history_id_seq, public.delivery_proofs_id_seq, public.gps_locations_id_seq
    TO fleet_api;
COMMIT;
