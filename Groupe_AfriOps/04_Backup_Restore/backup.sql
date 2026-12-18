--
-- PostgreSQL database dump
--

\restrict S48jrcJUis3HmnNA4VWbH0AL7II9HIbgywemCGuIMhiCjLpRhSYRhu9rPPNPmcx

-- Dumped from database version 16.16 (Debian 16.16-1.pgdg13+1)
-- Dumped by pg_dump version 16.16 (Debian 16.16-1.pgdg13+1)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: wallets; Type: TABLE; Schema: public; Owner: lab
--

CREATE TABLE public.wallets (
    id integer NOT NULL,
    balance integer NOT NULL
);


ALTER TABLE public.wallets OWNER TO lab;

--
-- Data for Name: wallets; Type: TABLE DATA; Schema: public; Owner: lab
--

COPY public.wallets (id, balance) FROM stdin;
1	100000
2	50000
\.


--
-- Name: wallets wallets_pkey; Type: CONSTRAINT; Schema: public; Owner: lab
--

ALTER TABLE ONLY public.wallets
    ADD CONSTRAINT wallets_pkey PRIMARY KEY (id);


--
-- PostgreSQL database dump complete
--

\unrestrict S48jrcJUis3HmnNA4VWbH0AL7II9HIbgywemCGuIMhiCjLpRhSYRhu9rPPNPmcx

