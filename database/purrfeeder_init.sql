-- ============================================================
-- PurrFeeder 智能宠物喂食器独立站 · 数据库初始化脚本（PostgreSQL）
-- 内容：全部数据表的建表语句、主键/外键/唯一约束、索引，以及每张表不少于 5 条的测试数据
-- 用法：在 PostgreSQL 新建空库后执行  psql -d <库名> -f purrfeeder_init.sql
-- 说明：products / product_variants / reviews / faqs / shipping_methods 等为站点基础数据，
--       其余为用户、订单、售后、埋点等演示测试数据。
-- ============================================================

--
-- PostgreSQL database dump
--

-- Dumped from database version 16.2
-- Dumped by pg_dump version 16.2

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
-- Name: addresses; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.addresses (
    id integer NOT NULL,
    user_id integer NOT NULL,
    name text DEFAULT ''::text NOT NULL,
    phone text DEFAULT ''::text NOT NULL,
    email text DEFAULT ''::text NOT NULL,
    country text DEFAULT '美国'::text NOT NULL,
    state text DEFAULT ''::text NOT NULL,
    city text DEFAULT ''::text NOT NULL,
    zip text DEFAULT ''::text NOT NULL,
    address text DEFAULT ''::text NOT NULL,
    updated_at text DEFAULT to_char(CURRENT_TIMESTAMP, 'YYYY-MM-DD HH24:MI:SS'::text) NOT NULL
);


--
-- Name: addresses_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.addresses_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: addresses_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.addresses_id_seq OWNED BY public.addresses.id;


--
-- Name: banners; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.banners (
    id integer NOT NULL,
    title text DEFAULT ''::text NOT NULL,
    subtitle text DEFAULT ''::text NOT NULL,
    title_en text DEFAULT ''::text NOT NULL,
    subtitle_en text DEFAULT ''::text NOT NULL,
    image text NOT NULL,
    link_url text DEFAULT '/products'::text NOT NULL,
    sort_order integer DEFAULT 0 NOT NULL,
    enabled integer DEFAULT 1 NOT NULL,
    created_at text DEFAULT to_char(CURRENT_TIMESTAMP, 'YYYY-MM-DD HH24:MI:SS'::text) NOT NULL
);


--
-- Name: banners_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.banners_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: banners_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.banners_id_seq OWNED BY public.banners.id;


--
-- Name: cart_items; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.cart_items (
    id integer NOT NULL,
    cart_id integer NOT NULL,
    product_id integer NOT NULL,
    variant text DEFAULT ''::text NOT NULL,
    qty integer DEFAULT 1 NOT NULL,
    created_at text DEFAULT to_char(CURRENT_TIMESTAMP, 'YYYY-MM-DD HH24:MI:SS'::text) NOT NULL
);


--
-- Name: cart_items_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.cart_items_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: cart_items_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.cart_items_id_seq OWNED BY public.cart_items.id;


--
-- Name: carts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.carts (
    id integer NOT NULL,
    user_id integer,
    session_key text,
    coupon_code text DEFAULT ''::text NOT NULL,
    created_at text DEFAULT to_char(CURRENT_TIMESTAMP, 'YYYY-MM-DD HH24:MI:SS'::text) NOT NULL,
    updated_at text DEFAULT to_char(CURRENT_TIMESTAMP, 'YYYY-MM-DD HH24:MI:SS'::text) NOT NULL
);


--
-- Name: carts_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.carts_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: carts_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.carts_id_seq OWNED BY public.carts.id;


--
-- Name: categories; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.categories (
    slug text NOT NULL,
    name text NOT NULL,
    name_en text NOT NULL,
    sort_order integer DEFAULT 0 NOT NULL
);


--
-- Name: coupons; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.coupons (
    code text NOT NULL,
    type text NOT NULL,
    value double precision NOT NULL,
    label text NOT NULL,
    min_subtotal double precision DEFAULT 0 NOT NULL,
    active integer DEFAULT 1 NOT NULL,
    max_uses integer DEFAULT 0 NOT NULL,
    used_count integer DEFAULT 0 NOT NULL,
    expires_at text DEFAULT ''::text NOT NULL,
    CONSTRAINT coupons_type_check CHECK ((type = ANY (ARRAY['percent'::text, 'fixed'::text])))
);


--
-- Name: events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.events (
    id integer NOT NULL,
    event text NOT NULL,
    payload text DEFAULT '{}'::text NOT NULL,
    created_at text DEFAULT to_char(CURRENT_TIMESTAMP, 'YYYY-MM-DD HH24:MI:SS'::text) NOT NULL
);


--
-- Name: events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.events_id_seq OWNED BY public.events.id;


--
-- Name: faqs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.faqs (
    id integer NOT NULL,
    category text NOT NULL,
    question text NOT NULL,
    question_en text DEFAULT ''::text NOT NULL,
    answer text NOT NULL,
    answer_en text DEFAULT ''::text NOT NULL,
    sort_order integer DEFAULT 0 NOT NULL,
    enabled integer DEFAULT 1 NOT NULL,
    updated_at text DEFAULT to_char(CURRENT_TIMESTAMP, 'YYYY-MM-DD HH24:MI:SS'::text) NOT NULL
);


--
-- Name: faqs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.faqs_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: faqs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.faqs_id_seq OWNED BY public.faqs.id;


--
-- Name: order_items; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.order_items (
    id integer NOT NULL,
    order_id integer NOT NULL,
    product_id integer NOT NULL,
    name text NOT NULL,
    variant text DEFAULT ''::text NOT NULL,
    price double precision NOT NULL,
    qty integer NOT NULL,
    img text DEFAULT ''::text NOT NULL
);


--
-- Name: order_items_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.order_items_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: order_items_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.order_items_id_seq OWNED BY public.order_items.id;


--
-- Name: orders; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.orders (
    id integer NOT NULL,
    order_no text NOT NULL,
    user_id integer,
    session_key text DEFAULT ''::text NOT NULL,
    visitor_id text DEFAULT ''::text NOT NULL,
    email text NOT NULL,
    name text NOT NULL,
    phone text NOT NULL,
    country text NOT NULL,
    state text NOT NULL,
    city text NOT NULL,
    zip text NOT NULL,
    address text NOT NULL,
    payment_method text NOT NULL,
    payment_name text NOT NULL,
    subtotal double precision NOT NULL,
    discount double precision DEFAULT 0 NOT NULL,
    shipping double precision DEFAULT 0 NOT NULL,
    total double precision NOT NULL,
    coupon_code text DEFAULT ''::text NOT NULL,
    status text DEFAULT '已下单'::text NOT NULL,
    status_index integer DEFAULT 0 NOT NULL,
    tracking_no text DEFAULT ''::text NOT NULL,
    shipping_carrier text DEFAULT ''::text NOT NULL,
    status_logs_json text DEFAULT '[]'::text NOT NULL,
    pay_status text DEFAULT 'paid'::text NOT NULL,
    pay_channel text DEFAULT ''::text NOT NULL,
    prepay_id text DEFAULT ''::text NOT NULL,
    paid_at text DEFAULT ''::text NOT NULL,
    created_at text DEFAULT to_char(CURRENT_TIMESTAMP, 'YYYY-MM-DD HH24:MI:SS'::text) NOT NULL
);


--
-- Name: orders_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.orders_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: orders_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.orders_id_seq OWNED BY public.orders.id;


--
-- Name: product_images; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.product_images (
    id integer NOT NULL,
    product_id integer NOT NULL,
    url text NOT NULL,
    alt text DEFAULT ''::text NOT NULL,
    sort_order integer DEFAULT 0 NOT NULL
);


--
-- Name: product_images_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.product_images_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: product_images_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.product_images_id_seq OWNED BY public.product_images.id;


--
-- Name: product_variants; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.product_variants (
    id integer NOT NULL,
    product_id integer NOT NULL,
    color text DEFAULT ''::text NOT NULL,
    size text DEFAULT ''::text NOT NULL,
    label text DEFAULT ''::text NOT NULL,
    sku text NOT NULL,
    price double precision NOT NULL,
    stock integer DEFAULT 100 NOT NULL,
    is_default integer DEFAULT 0 NOT NULL
);


--
-- Name: product_variants_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.product_variants_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: product_variants_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.product_variants_id_seq OWNED BY public.product_variants.id;


--
-- Name: products; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.products (
    id integer NOT NULL,
    category text NOT NULL,
    name text NOT NULL,
    name_en text DEFAULT ''::text NOT NULL,
    price double precision NOT NULL,
    origin_price double precision,
    img text NOT NULL,
    sales integer DEFAULT 0 NOT NULL,
    newest integer DEFAULT 0 NOT NULL,
    pet text DEFAULT '通用'::text NOT NULL,
    multi text DEFAULT '单宠'::text NOT NULL,
    cap text DEFAULT '3L 以下'::text NOT NULL,
    rating double precision DEFAULT 4.8 NOT NULL,
    badge text DEFAULT ''::text NOT NULL,
    tag text DEFAULT ''::text NOT NULL,
    description text DEFAULT ''::text NOT NULL,
    description_en text DEFAULT ''::text NOT NULL,
    badge_en text DEFAULT ''::text NOT NULL,
    tag_en text DEFAULT ''::text NOT NULL,
    stock integer DEFAULT 100 NOT NULL,
    is_featured integer DEFAULT 0 NOT NULL,
    is_addon integer DEFAULT 0 NOT NULL,
    on_shelf integer DEFAULT 1 NOT NULL,
    hot_sort integer DEFAULT 0 NOT NULL
);


--
-- Name: returns; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.returns (
    id integer NOT NULL,
    return_no text NOT NULL,
    user_id integer,
    order_id integer NOT NULL,
    type text NOT NULL,
    reason text NOT NULL,
    status text DEFAULT '待审核'::text NOT NULL,
    review_note text DEFAULT ''::text NOT NULL,
    reviewed_at text DEFAULT ''::text NOT NULL,
    refunded_at text DEFAULT ''::text NOT NULL,
    created_at text DEFAULT to_char(CURRENT_TIMESTAMP, 'YYYY-MM-DD HH24:MI:SS'::text) NOT NULL
);


--
-- Name: returns_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.returns_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: returns_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.returns_id_seq OWNED BY public.returns.id;


--
-- Name: reviews; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.reviews (
    id integer NOT NULL,
    product_id integer NOT NULL,
    author text NOT NULL,
    avatar text DEFAULT ''::text NOT NULL,
    location text DEFAULT ''::text NOT NULL,
    rating double precision DEFAULT 4.9 NOT NULL,
    text text NOT NULL,
    text_en text DEFAULT ''::text NOT NULL,
    location_en text DEFAULT ''::text NOT NULL,
    variant_label text DEFAULT ''::text NOT NULL,
    is_featured integer DEFAULT 0 NOT NULL,
    status text DEFAULT 'visible'::text NOT NULL,
    created_at text DEFAULT to_char(CURRENT_TIMESTAMP, 'YYYY-MM-DD HH24:MI:SS'::text) NOT NULL
);


--
-- Name: reviews_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.reviews_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: reviews_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.reviews_id_seq OWNED BY public.reviews.id;


--
-- Name: shipping_methods; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.shipping_methods (
    id integer NOT NULL,
    code text NOT NULL,
    method text NOT NULL,
    method_en text DEFAULT ''::text NOT NULL,
    eta text NOT NULL,
    eta_en text DEFAULT ''::text NOT NULL,
    fee text NOT NULL,
    fee_en text DEFAULT ''::text NOT NULL,
    duty text NOT NULL,
    duty_en text DEFAULT ''::text NOT NULL,
    sort_order integer DEFAULT 0 NOT NULL,
    enabled integer DEFAULT 1 NOT NULL
);


--
-- Name: shipping_methods_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.shipping_methods_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: shipping_methods_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.shipping_methods_id_seq OWNED BY public.shipping_methods.id;


--
-- Name: subscriptions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.subscriptions (
    id integer NOT NULL,
    email text NOT NULL,
    user_id integer,
    active integer DEFAULT 1 NOT NULL,
    created_at text DEFAULT to_char(CURRENT_TIMESTAMP, 'YYYY-MM-DD HH24:MI:SS'::text) NOT NULL
);


--
-- Name: subscriptions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.subscriptions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: subscriptions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.subscriptions_id_seq OWNED BY public.subscriptions.id;


--
-- Name: user_prefs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.user_prefs (
    user_id integer NOT NULL,
    privacy_mode integer DEFAULT 1 NOT NULL,
    pay_pref text DEFAULT 'paypal'::text NOT NULL,
    cookie_choice text DEFAULT ''::text NOT NULL,
    lang text DEFAULT 'zh'::text NOT NULL,
    updated_at text DEFAULT to_char(CURRENT_TIMESTAMP, 'YYYY-MM-DD HH24:MI:SS'::text) NOT NULL
);


--
-- Name: users; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.users (
    id integer NOT NULL,
    username text NOT NULL,
    name text NOT NULL,
    email text NOT NULL,
    password_hash text NOT NULL,
    is_admin integer DEFAULT 0 NOT NULL,
    status text DEFAULT 'active'::text NOT NULL,
    created_at text DEFAULT to_char(CURRENT_TIMESTAMP, 'YYYY-MM-DD HH24:MI:SS'::text) NOT NULL
);


--
-- Name: users_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.users_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: users_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.users_id_seq OWNED BY public.users.id;


--
-- Name: verification_codes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.verification_codes (
    id integer NOT NULL,
    target text NOT NULL,
    channel text NOT NULL,
    purpose text DEFAULT 'register'::text NOT NULL,
    code text NOT NULL,
    used integer DEFAULT 0 NOT NULL,
    attempts integer DEFAULT 0 NOT NULL,
    expires_at bigint NOT NULL,
    created_at text DEFAULT to_char(CURRENT_TIMESTAMP, 'YYYY-MM-DD HH24:MI:SS'::text) NOT NULL
);


--
-- Name: verification_codes_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.verification_codes_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: verification_codes_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.verification_codes_id_seq OWNED BY public.verification_codes.id;


--
-- Name: addresses id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.addresses ALTER COLUMN id SET DEFAULT nextval('public.addresses_id_seq'::regclass);


--
-- Name: banners id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.banners ALTER COLUMN id SET DEFAULT nextval('public.banners_id_seq'::regclass);


--
-- Name: cart_items id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cart_items ALTER COLUMN id SET DEFAULT nextval('public.cart_items_id_seq'::regclass);


--
-- Name: carts id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.carts ALTER COLUMN id SET DEFAULT nextval('public.carts_id_seq'::regclass);


--
-- Name: events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.events ALTER COLUMN id SET DEFAULT nextval('public.events_id_seq'::regclass);


--
-- Name: faqs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.faqs ALTER COLUMN id SET DEFAULT nextval('public.faqs_id_seq'::regclass);


--
-- Name: order_items id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.order_items ALTER COLUMN id SET DEFAULT nextval('public.order_items_id_seq'::regclass);


--
-- Name: orders id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.orders ALTER COLUMN id SET DEFAULT nextval('public.orders_id_seq'::regclass);


--
-- Name: product_images id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.product_images ALTER COLUMN id SET DEFAULT nextval('public.product_images_id_seq'::regclass);


--
-- Name: product_variants id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.product_variants ALTER COLUMN id SET DEFAULT nextval('public.product_variants_id_seq'::regclass);


--
-- Name: returns id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.returns ALTER COLUMN id SET DEFAULT nextval('public.returns_id_seq'::regclass);


--
-- Name: reviews id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reviews ALTER COLUMN id SET DEFAULT nextval('public.reviews_id_seq'::regclass);


--
-- Name: shipping_methods id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.shipping_methods ALTER COLUMN id SET DEFAULT nextval('public.shipping_methods_id_seq'::regclass);


--
-- Name: subscriptions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.subscriptions ALTER COLUMN id SET DEFAULT nextval('public.subscriptions_id_seq'::regclass);


--
-- Name: users id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users ALTER COLUMN id SET DEFAULT nextval('public.users_id_seq'::regclass);


--
-- Name: verification_codes id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.verification_codes ALTER COLUMN id SET DEFAULT nextval('public.verification_codes_id_seq'::regclass);


--
-- Data for Name: addresses; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.addresses VALUES (1, 1, '林小雨', '+1 555 010 1001', 'buyer.lin@demo.purrfeeder.local', '美国', 'CA', 'San Jose', '95112', '128 Spring St, Apt 4', '2026-12-30 09:24:40');
INSERT INTO public.addresses VALUES (2, 2, '陈一鸣', '+1 555 010 1002', 'buyer.chen@demo.purrfeeder.local', '美国', 'NY', 'New York', '10001', '55 West 21st St', '2026-12-30 09:24:40');
INSERT INTO public.addresses VALUES (3, 3, '王可可', '+1 555 010 1003', 'buyer.wang@demo.purrfeeder.local', '加拿大', 'ON', 'Toronto', 'M5V 2T6', '301 King St W', '2026-12-30 09:24:40');
INSERT INTO public.addresses VALUES (4, 4, '赵大宝', '+1 555 010 1004', 'buyer.zhao@demo.purrfeeder.local', '美国', 'TX', 'Austin', '73301', '900 Congress Ave', '2026-12-30 09:24:40');
INSERT INTO public.addresses VALUES (5, 5, '系统管理员', '+1 555 010 1000', 'admin@purrfeeder.com', '美国', 'CA', 'San Francisco', '94105', '1 Market St', '2026-12-30 09:24:40');


--
-- Data for Name: banners; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.banners VALUES (1, '多宠家庭，
终于知道每只吃了多少', 'AI 识别每只宠物，
远程记录进食量', 'Multi-pet home,
finally know how much each one eats', 'AI recognizes each pet,
logs intake remotely', 'images/home-hero.jpg', '/products', 1, 1, '2026-12-30 09:24:39');
INSERT INTO public.banners VALUES (2, '双十二囤粮季', '主粮 + 配件满减，多宠家庭一次备齐', 'December Stock-up Sale', 'Save more on food and accessories for multi-pet homes', 'images/home-hero.jpg', '/products', 2, 0, '2026-12-30 09:24:40');
INSERT INTO public.banners VALUES (3, '新客首单立减', '注册即领新人优惠券', 'New Member Offer', 'Sign up to claim your first-order coupon', 'images/home-hero.jpg', '/products', 3, 0, '2026-12-30 09:24:40');
INSERT INTO public.banners VALUES (4, '海外仓直发', '北美海外仓 2–3 个工作日送达', 'Ships from Our Overseas Warehouse', 'Arrives in 2–3 business days', 'images/home-hero.jpg', '/products', 4, 0, '2026-12-30 09:24:40');
INSERT INTO public.banners VALUES (5, '旧机换新计划', '老用户以旧换新享额外补贴', 'Trade-in Program', 'Extra credit for returning users', 'images/home-hero.jpg', '/products', 5, 0, '2026-12-30 09:24:40');


--
-- Data for Name: cart_items; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.cart_items VALUES (1, 1, 1, '深青绿 · 3L', 1, '2026-12-30 09:24:40');
INSERT INTO public.cart_items VALUES (2, 2, 2, '', 2, '2026-12-30 09:24:40');
INSERT INTO public.cart_items VALUES (3, 3, 3, '', 1, '2026-12-30 09:24:40');
INSERT INTO public.cart_items VALUES (4, 4, 4, '', 1, '2026-12-30 09:24:40');
INSERT INTO public.cart_items VALUES (5, 5, 1, '象牙白 · 3L', 1, '2026-12-30 09:24:40');


--
-- Data for Name: carts; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.carts VALUES (1, 1, NULL, '', '2026-12-30 09:24:40', '2026-12-30 09:24:40');
INSERT INTO public.carts VALUES (2, 2, NULL, '', '2026-12-30 09:24:40', '2026-12-30 09:24:40');
INSERT INTO public.carts VALUES (3, 3, NULL, '', '2026-12-30 09:24:40', '2026-12-30 09:24:40');
INSERT INTO public.carts VALUES (4, 4, NULL, '', '2026-12-30 09:24:40', '2026-12-30 09:24:40');
INSERT INTO public.carts VALUES (5, 5, NULL, '', '2026-12-30 09:24:40', '2026-12-30 09:24:40');
INSERT INTO public.carts VALUES (6, NULL, 'demo-guest-cart-session', '', '2026-12-30 09:24:40', '2026-12-30 09:24:40');


--
-- Data for Name: categories; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.categories VALUES ('main', '喂食器主机', 'Smart Feeders', 1);
INSERT INTO public.categories VALUES ('parts', '配件', 'Accessories', 2);
INSERT INTO public.categories VALUES ('consumables', '耗材', 'Food & Consumables', 3);
INSERT INTO public.categories VALUES ('cat-health', '宠物保健', 'Pet Health', 4);
INSERT INTO public.categories VALUES ('cat-toys', '宠物玩具', 'Pet Toys', 5);


--
-- Data for Name: coupons; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.coupons VALUES ('PURR10', 'percent', 10, 'PURR10（9 折）', 0, 1, 0, 0, '');
INSERT INTO public.coupons VALUES ('WELCOME', 'fixed', 20, 'WELCOME（立减 $20）', 0, 1, 0, 0, '');
INSERT INTO public.coupons VALUES ('WELCOME15', 'percent', 15, '新人首单 85 折', 50, 0, 0, 0, '2026-12-31');
INSERT INTO public.coupons VALUES ('FEST30', 'fixed', 30, '年终大促满 $200 减 $30', 200, 0, 0, 0, '2026-12-31');
INSERT INTO public.coupons VALUES ('OLDBIRD5', 'fixed', 5, '历史活动券（已停用）', 0, 0, 0, 0, '2026-06-30');


--
-- Data for Name: events; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.events VALUES (1, 'page_view', '{"path": "/"}', '2026-12-25 10:00:00');
INSERT INTO public.events VALUES (2, 'page_view', '{"path": "/products"}', '2026-12-25 10:01:00');
INSERT INTO public.events VALUES (3, 'view_item', '{"product_id": 1}', '2026-12-25 10:02:00');
INSERT INTO public.events VALUES (4, 'add_to_cart', '{"product_id": 1, "qty": 1}', '2026-12-25 10:03:00');
INSERT INTO public.events VALUES (5, 'begin_checkout', '{"items": 1, "value": 89.0}', '2026-12-25 10:04:00');


--
-- Data for Name: faqs; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.faqs VALUES (1, 'orders', '下单后怎么付款？支持哪些支付方式？', 'How do I pay after placing an order? Which payment methods are supported?', '支持微信支付、支付宝和 PayPal。提交订单后会跳转到模拟收银台完成支付；当前为演示环境，所有渠道都不会产生真实扣款。支付成功后订单会出现在「我的账户 · 订单」中。', 'We support WeChat Pay, Alipay and PayPal. After you submit an order you''ll be taken to the simulated checkout to complete payment; this is a demo environment, so no real charge is made on any channel. Once payment succeeds, the order appears under My Account · Orders.', 1, 1, '2026-12-30 09:24:39');
INSERT INTO public.faqs VALUES (2, 'orders', '未付款的订单可以取消吗？', 'Can I cancel an unpaid order?', '可以。在「我的账户 · 订单」中找到待付款订单，点击「取消订单」即可；取消后会立即释放下单时预扣的商品库存，需要时重新下单即可。', 'Yes. Go to My Account · Orders, find the unpaid order and click Cancel Order. Reserved stock is released immediately, and you can place a new order whenever you''re ready.', 2, 1, '2026-12-30 09:24:39');
INSERT INTO public.faqs VALUES (3, 'shipping', '多久发货？一般多久能收到？', 'When will my order ship, and how long does delivery take?', '订单在付款成功后 1 个工作日内处理发出。北美直邮预计 5–7 个工作日送达，海外仓发货预计 2–3 个工作日送达；物流单号会同步到订单页，并发送到你的下单邮箱。', 'Orders are processed and shipped within 1 business day after payment. North America direct shipping takes 5–7 business days, and overseas warehouse delivery takes 2–3 business days. The tracking number is synced to your order page and sent to your order email.', 3, 1, '2026-12-30 09:24:39');
INSERT INTO public.faqs VALUES (4, 'shipping', '运费和关税怎么算？支持哪些地区？', 'How are shipping fees and duties calculated? Which regions do you ship to?', '目前支持美国与加拿大地址，北美直邮运费 $0.00（包邮），海外仓发货免费；北美直邮关税以目的地当地政策为准，海外仓发货无关税。其他国家或地区可以联系客服登记到货通知。', 'We currently ship to addresses in the United States and Canada. North America direct shipping is $0.00 (free) and overseas warehouse shipping is free. Duties for direct shipping depend on local destination rules; warehouse shipments have no duties. For other regions, contact support to register for a restock notification.', 4, 1, '2026-12-30 09:24:39');
INSERT INTO public.faqs VALUES (5, 'returns', '怎么申请退换货或保修？', 'How do I request a return, exchange or warranty service?', '登录后前往「我的账户 · 退换与保修申请」，填写订单号、申请类型和原因。客服会在 1–2 个工作日内完成审核并邮件告知寄回地址；收到并验收退回商品后，退款会在 5–7 个工作日内原路退回。', 'Sign in and go to My Account · Returns & Warranty, then enter the order number, request type and reason. Support reviews requests within 1–2 business days and emails you the return address. Once the item is received and inspected, the refund is sent back to the original payment method within 5–7 business days.', 5, 1, '2026-12-30 09:24:39');
INSERT INTO public.faqs VALUES (6, 'returns', '哪些情况不在两年质保范围内？', 'What isn''t covered by the 2-year warranty?', '自签收之日起 2 年内，正常使用下出现的非人为质量问题提供免费维修或更换。人为损坏，以及未按说明书安装、使用、清洁或检查电源造成的损坏不在质保范围内。', 'For 2 years from delivery, non-human-fault quality issues under normal use are covered by free repair or replacement. Human-caused damage, or damage from failing to install, use, clean or check the power supply according to the manual, is not covered.', 6, 1, '2026-12-30 09:24:39');
INSERT INTO public.faqs VALUES (7, 'product', '喂食器怎么清洗？哪些部件可以拆？', 'How do I clean the feeder, and which parts detach?', '粮仓与食盆可以一键拆下清洗，支持洗碗机清洗；主机部分请用柔软干布擦拭，避免水冲洗机身、电源接口和出粮结构内部。', 'The food bin and bowl detach with one click and are dishwasher safe. Wipe the main unit with a soft dry cloth, and avoid rinsing the body, power port or internal dispensing mechanism with water.', 7, 1, '2026-12-30 09:24:39');
INSERT INTO public.faqs VALUES (8, 'product', '隐私模式是什么？在哪里开启？', 'What is Privacy Mode, and where do I turn it on?', '开启隐私模式后，摄像头画面只在设备本地完成宠物识别，不上传云端，App 只显示进食量等必要数据。你可以在产品详情页的隐私模式演示区，或「我的账户 · 隐私设置」中开启或关闭。', 'With Privacy Mode on, camera footage is processed locally on the device for pet recognition and is not uploaded to the cloud; the app only shows necessary data such as intake amounts. You can turn it on or off in the Privacy Mode demo on the product page or under My Account · Privacy Settings.', 8, 1, '2026-12-30 09:24:39');
INSERT INTO public.faqs VALUES (9, 'product', '偶尔卡粮或出粮不准怎么办？', 'What should I do if kibble occasionally jams or portions seem off?', '单次出粮精度为 ±3g，粮仓满粮状态下最长约可续航 30 天。如果出现卡粮，请先确认粮粒尺寸合适并清理出粮口；若问题持续，请拍下视频并连同订单号联系客服。', 'Each portion is weighed to ±3g, and a full bin lasts up to about 30 days. If kibble jams, first check that the kibble size is suitable and clear the outlet. If the issue persists, take a short video and contact support with your order number.', 9, 1, '2026-12-30 09:24:39');


--
-- Data for Name: order_items; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.order_items VALUES (1, 1, 1, 'PurrFeeder 智能喂食器 标准款', '深青绿 · 3L', 89, 1, 'images/product_1.png');
INSERT INTO public.order_items VALUES (2, 2, 1, 'PurrFeeder 智能喂食器 标准款', '深青绿 · 3L', 89, 1, 'images/product_1.png');
INSERT INTO public.order_items VALUES (3, 3, 1, 'PurrFeeder 智能喂食器 标准款', '深青绿 · 3L', 89, 1, 'images/product_1.png');
INSERT INTO public.order_items VALUES (4, 4, 1, 'PurrFeeder 智能喂食器 标准款', '深青绿 · 3L', 89, 1, 'images/product_1.png');
INSERT INTO public.order_items VALUES (5, 5, 1, 'PurrFeeder 智能喂食器 标准款', '深青绿 · 3L', 89, 1, 'images/product_1.png');
INSERT INTO public.order_items VALUES (6, 6, 1, 'PurrFeeder 智能喂食器 标准款', '深青绿 · 3L', 89, 1, 'images/product_1.png');


--
-- Data for Name: orders; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.orders VALUES (1, 'PF20261220-001', 2, '', '', 'buyer.lin@demo.purrfeeder.local', '林小雨', '+1 555 010 2000', '美国', 'CA', 'San Jose', '95112', '128 Spring St', 'wechat', '微信支付', 89, 0, 0, 89, '', '已签收', 3, 'PFTRK20261220001', 'DHL', '[{"status": "已签收", "time": "2026-12-20 09:15:00"}]', 'paid', 'wechat', '', '2026-12-20 09:15:00', '2026-12-20 09:15:00');
INSERT INTO public.orders VALUES (2, 'PF20261221-001', 3, '', '', 'buyer.chen@demo.purrfeeder.local', '陈一鸣', '+1 555 010 2000', '美国', 'CA', 'San Jose', '95112', '128 Spring St', 'alipay', '支付宝支付', 89, 0, 0, 89, '', '已发货', 1, 'PFTRK20261221001', 'UPS', '[{"status": "已发货", "time": "2026-12-21 14:30:00"}]', 'paid', 'alipay', '', '2026-12-21 14:30:00', '2026-12-21 14:30:00');
INSERT INTO public.orders VALUES (3, 'PF20261222-001', 4, '', '', 'buyer.wang@demo.purrfeeder.local', '王可可', '+1 555 010 2000', '美国', 'CA', 'San Jose', '95112', '128 Spring St', 'paypal', 'PayPal', 89, 0, 0, 89, '', '已下单', 0, '', '', '[{"status": "已下单", "time": "2026-12-22 11:05:00"}]', 'paid', 'paypal', '', '2026-12-22 11:05:00', '2026-12-22 11:05:00');
INSERT INTO public.orders VALUES (4, 'PF20261223-001', 5, '', '', 'buyer.zhao@demo.purrfeeder.local', '赵大宝', '+1 555 010 2000', '美国', 'CA', 'San Jose', '95112', '128 Spring St', 'wechat', '微信支付', 89, 0, 0, 89, '', '运输中', 2, 'PFTRK20261223001', 'FedEx', '[{"status": "运输中", "time": "2026-12-23 16:40:00"}]', 'paid', 'wechat', '', '2026-12-23 16:40:00', '2026-12-23 16:40:00');
INSERT INTO public.orders VALUES (5, 'PF20261224-001', 2, '', '', 'buyer.lin@demo.purrfeeder.local', '林小雨', '+1 555 010 2000', '美国', 'CA', 'San Jose', '95112', '128 Spring St', 'alipay', '支付宝支付', 89, 0, 0, 89, '', '已取消', 0, '', '', '[{"status": "已取消", "time": "2026-12-24 10:20:00"}]', 'unpaid', 'alipay', '', '', '2026-12-24 10:20:00');
INSERT INTO public.orders VALUES (6, 'PF20261226-001', 3, '', '', 'buyer.chen@demo.purrfeeder.local', '陈一鸣', '+1 555 010 2000', '美国', 'CA', 'San Jose', '95112', '128 Spring St', 'wechat', '微信支付', 89, 0, 0, 89, '', '已发货', 1, 'PFTRK20261226001', 'USPS', '[{"status": "已发货", "time": "2026-12-26 08:50:00"}]', 'paid', 'wechat', '', '2026-12-26 08:50:00', '2026-12-26 08:50:00');


--
-- Data for Name: product_images; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.product_images VALUES (1, 1, 'images/detail-hero.png', 'PurrFeeder 智能喂食器 标准款场景图', 1);
INSERT INTO public.product_images VALUES (2, 1, 'images/image@1x (9).png', 'PurrFeeder 智能喂食器 标准款近景图', 2);
INSERT INTO public.product_images VALUES (3, 1, 'images/detail-demo.png', '防卡粮慢动作演示', 3);
INSERT INTO public.product_images VALUES (4, 2, 'images/product_1_silent.jpg', 'PurrFeeder 智能喂食器 静音款', 1);
INSERT INTO public.product_images VALUES (5, 3, 'images/product_1_cat.jpg', 'PurrFeeder 智能喂食器 猫用款', 1);
INSERT INTO public.product_images VALUES (6, 4, 'images/product_1_dog.jpg', 'PurrFeeder 智能喂食器 犬用款', 1);
INSERT INTO public.product_images VALUES (7, 5, 'images/product_1_large.jpg', 'PurrFeeder 智能喂食器 大容量款', 1);
INSERT INTO public.product_images VALUES (8, 6, 'images/product_1_cat.jpg', 'PurrFeeder 智能喂食器 迷你款', 1);
INSERT INTO public.product_images VALUES (9, 7, 'images/product_1_large.jpg', 'PurrFeeder 智能喂食器 Pro 款', 1);
INSERT INTO public.product_images VALUES (10, 8, 'images/product_1_dog.jpg', 'PurrFeeder 智能喂食器 双碗款', 1);
INSERT INTO public.product_images VALUES (11, 9, 'images/product_1_silent.jpg', 'PurrFeeder 智能喂食器 轻量款', 1);
INSERT INTO public.product_images VALUES (12, 10, 'images/product_1_large.jpg', 'PurrFeeder 智能喂食器 尊享款', 1);
INSERT INTO public.product_images VALUES (13, 11, 'images/product_1_dog.jpg', 'PurrFeeder 智能喂食器 基础款', 1);
INSERT INTO public.product_images VALUES (14, 12, 'images/product_1_silent.jpg', 'PurrFeeder 智能喂食器 升级款', 1);
INSERT INTO public.product_images VALUES (15, 13, 'images/product_1_dog.jpg', 'PurrFeeder 智能喂食器 小型犬款', 1);
INSERT INTO public.product_images VALUES (16, 14, 'images/product_1_cat.jpg', 'PurrFeeder 智能喂食器 双猫款', 1);
INSERT INTO public.product_images VALUES (17, 15, 'images/product_1_cat.jpg', 'PurrFeeder 智能喂食器 入门款', 1);
INSERT INTO public.product_images VALUES (18, 16, 'images/product_2.png', '不锈钢双碗配件', 1);
INSERT INTO public.product_images VALUES (19, 17, 'images/product_3.png', '陶瓷慢食碗', 1);
INSERT INTO public.product_images VALUES (20, 18, 'images/acc-scoop.png', '喂食器量杯勺', 1);
INSERT INTO public.product_images VALUES (21, 19, 'images/acc-bin.png', '防潮干燥储粮桶', 1);
INSERT INTO public.product_images VALUES (22, 20, 'images/product_4.png', '清洁刷与量勺套装', 1);
INSERT INTO public.product_images VALUES (23, 21, 'images/acc-bowl.png', '304 不锈钢食碗', 1);
INSERT INTO public.product_images VALUES (24, 22, 'images/product_2.png', '不锈钢双碗替换装', 1);
INSERT INTO public.product_images VALUES (25, 23, 'images/product_3.png', '陶瓷碗替换装', 1);
INSERT INTO public.product_images VALUES (26, 24, 'images/product_5.png', '无谷全价猫粮 2kg', 1);
INSERT INTO public.product_images VALUES (27, 25, 'images/product_5.png', '冻干混合狗粮 5kg', 1);
INSERT INTO public.product_images VALUES (28, 26, 'images/product_3.png', '幼猫营养粮 1.5kg', 1);
INSERT INTO public.product_images VALUES (29, 27, 'images/product_5.png', '成犬低敏粮 3kg', 1);
INSERT INTO public.product_images VALUES (30, 28, 'images/product_5.png', '猫零食冻干 500g', 1);
INSERT INTO public.product_images VALUES (31, 29, 'images/product_3.png', '犬用全价粮 1.5kg', 1);
INSERT INTO public.product_images VALUES (32, 2, 'images/story/p02-scene.jpg', '卧室里银渐层猫低头在 PurrFeeder 静音款前进食', 2);
INSERT INTO public.product_images VALUES (33, 2, 'images/story/p02-detail.jpg', '静音款侧面吸音孔阵列与不锈钢碗特写', 3);
INSERT INTO public.product_images VALUES (34, 3, 'images/story/p03-scene.jpg', '窗边木桌上橘猫低头吃 PurrFeeder 猫用款量出的小份猫粮', 2);
INSERT INTO public.product_images VALUES (35, 3, 'images/story/p03-detail.jpg', '猫用款猫耳顶盖与单碗特写', 3);
INSERT INTO public.product_images VALUES (36, 4, 'images/story/p04-scene.jpg', '玄关里拉布拉多低头在 PurrFeeder 犬用款双碗前吃狗粮', 2);
INSERT INTO public.product_images VALUES (37, 4, 'images/story/p04-detail.jpg', '犬用款加宽出粮口与宽体双碗落粮特写', 3);
INSERT INTO public.product_images VALUES (38, 5, 'images/story/p05-scene.jpg', '客厅里两只猫和一只柯基围着 PurrFeeder 大容量款进食', 2);
INSERT INTO public.product_images VALUES (39, 5, 'images/story/p05-detail.jpg', '大容量款加高粮仓与密封盖特写', 3);
INSERT INTO public.product_images VALUES (40, 6, 'images/story/p06-scene.jpg', '小厨房台面上咖啡杯旁的 PurrFeeder 迷你款与一只小猫', 2);
INSERT INTO public.product_images VALUES (41, 6, 'images/story/p06-detail.jpg', '迷你款俯拍：小巧机身与出粮口特写', 3);
INSERT INTO public.product_images VALUES (42, 7, 'images/story/p07-scene.jpg', '客厅里两只猫和一只柯基在 PurrFeeder Pro 双碗前分餐', 2);
INSERT INTO public.product_images VALUES (43, 7, 'images/story/p07-detail.jpg', 'Pro 款暖砂色双碗分餐与大粮仓特写', 3);
INSERT INTO public.product_images VALUES (44, 8, 'images/story/p08-scene.jpg', '两只金毛并排站在 PurrFeeder 双碗款前同时吃狗粮', 2);
INSERT INTO public.product_images VALUES (45, 8, 'images/story/p08-detail.jpg', '双碗款两只不锈钢碗均匀落粮特写', 3);
INSERT INTO public.product_images VALUES (46, 9, 'images/story/p09-scene.jpg', '阳台行李箱旁放着 PurrFeeder 轻量款，一只猫在旁进食', 2);
INSERT INTO public.product_images VALUES (47, 9, 'images/story/p09-detail.jpg', '轻量款纤细机身侧面特写', 3);
INSERT INTO public.product_images VALUES (48, 10, 'images/story/p10-scene.jpg', '大理石地板上的布偶猫在 PurrFeeder 尊享款前进食', 2);
INSERT INTO public.product_images VALUES (49, 10, 'images/story/p10-detail.jpg', '尊享款多层密封圈与称重底座特写', 3);
INSERT INTO public.product_images VALUES (50, 11, 'images/story/p11-scene.jpg', '玄关里柴犬低头在 PurrFeeder 基础款双碗前进食', 2);
INSERT INTO public.product_images VALUES (51, 11, 'images/story/p11-detail.jpg', '基础款顶部大按键面板与双碗特写', 3);
INSERT INTO public.product_images VALUES (52, 12, 'images/story/p12-scene.jpg', '海景窗边一只英短在 PurrFeeder 升级款前进食', 2);
INSERT INTO public.product_images VALUES (53, 12, 'images/story/p12-detail.jpg', '升级款顶盖密封圈与防潮粮仓特写', 3);
INSERT INTO public.product_images VALUES (54, 13, 'images/story/p13-scene.jpg', '地毯上一只腊肠幼犬在 PurrFeeder 小型犬款前进食', 2);
INSERT INTO public.product_images VALUES (55, 13, 'images/story/p13-detail.jpg', '小型犬款细颗粒落粮特写', 3);
INSERT INTO public.product_images VALUES (56, 14, 'images/story/p14-scene.jpg', '两只猫并排站在 PurrFeeder 双猫款的两个食盆前分食', 2);
INSERT INTO public.product_images VALUES (57, 14, 'images/story/p14-detail.jpg', '双猫款左右独立食盆出粮特写', 3);
INSERT INTO public.product_images VALUES (58, 15, 'images/story/p15-scene.jpg', '学生公寓窗边小桌上放着 PurrFeeder 入门款，一只白猫在旁进食', 2);
INSERT INTO public.product_images VALUES (59, 15, 'images/story/p15-detail.jpg', '入门款简洁机身与单碗特写', 3);
INSERT INTO public.product_images VALUES (60, 16, 'images/story/p16-scene.jpg', '厨房台面上 PurrFeeder 不锈钢双碗与喂食器旁的猫', 2);
INSERT INTO public.product_images VALUES (61, 16, 'images/story/p16-detail.jpg', '304 不锈钢双碗拉丝内壁与卡扣特写', 3);
INSERT INTO public.product_images VALUES (62, 17, 'images/story/p17-scene.jpg', '厨房地板上比格犬低头吃 PurrFeeder 陶瓷慢食碗里的狗粮', 2);
INSERT INTO public.product_images VALUES (63, 17, 'images/story/p17-detail.jpg', '陶瓷慢食碗俯拍：凸点纹路特写', 3);
INSERT INTO public.product_images VALUES (64, 18, 'images/story/p18-scene.jpg', '米白色量勺从透明粮袋里舀起一勺猫粮，旁边是打开的深青色喂食器粮仓', 2);
INSERT INTO public.product_images VALUES (65, 18, 'images/story/p18-detail.jpg', '量勺圆润勺口、长手柄与勺内刻度线特写', 3);
INSERT INTO public.product_images VALUES (66, 19, 'images/story/p19-scene.jpg', '储物间木架上的灰色密封储粮桶，桶内装着半桶猫粮，旁边有粮袋和干燥剂', 2);
INSERT INTO public.product_images VALUES (67, 19, 'images/story/p19-detail.jpg', '储粮桶俯拍：桶口密封盖、提手与桶内猫粮颗粒特写', 3);
INSERT INTO public.product_images VALUES (68, 20, 'images/story/p20-scene.jpg', '厨房水槽旁大理石台面上的清洁刷与量勺套装，刷子带水珠，旁边是拆下的喂食器粮仓', 2);
INSERT INTO public.product_images VALUES (69, 20, 'images/story/p20-detail.jpg', '清洁刷细长刷头、刷毛与量勺浅碗特写', 3);
INSERT INTO public.product_images VALUES (70, 21, 'images/story/p21-scene.jpg', '厨房浅木色地板上一只橘猫低头吃 PurrFeeder 304 不锈钢食碗里的猫粮', 2);
INSERT INTO public.product_images VALUES (71, 21, 'images/story/p21-detail.jpg', '304 不锈钢食碗拉丝内壁、圆润碗沿与碗身特写', 3);
INSERT INTO public.product_images VALUES (72, 22, 'images/story/p22-scene.jpg', '厨房台面上两只替换新碗并排放着，旁边是拆下旧碗的深青色喂食器和两只猫', 2);
INSERT INTO public.product_images VALUES (73, 22, 'images/story/p22-detail.jpg', '不锈钢双碗替换装碗底卡扣与厚实碗沿特写', 3);
INSERT INTO public.product_images VALUES (74, 23, 'images/story/p23-scene.jpg', '浅木色地板上奶白色陶瓷宠物碗，小型犬在碗边吃狗粮', 2);
INSERT INTO public.product_images VALUES (75, 23, 'images/story/p23-detail.jpg', '陶瓷碗光滑釉面、圆润碗沿与厚实碗身特写', 3);
INSERT INTO public.product_images VALUES (76, 24, 'images/story/p24-scene.jpg', '猫在厨房台面上的食碗前吃 PurrFeeder 无谷猫粮，旁边是深青色喂食器出粮口', 2);
INSERT INTO public.product_images VALUES (77, 24, 'images/story/p24-detail.jpg', '无谷猫粮颗粒的微距特写，酥脆质感与均匀烘焙色', 3);
INSERT INTO public.product_images VALUES (78, 25, 'images/story/p25-scene.jpg', '明亮厨房地板上金毛低头吃混着冻干块的 PurrFeeder 狗粮', 2);
INSERT INTO public.product_images VALUES (79, 25, 'images/story/p25-detail.jpg', '狗粮颗粒与浅色冻干块混合的微距特写', 3);
INSERT INTO public.product_images VALUES (80, 26, 'images/story/p26-scene.jpg', '窗边柔软毛毯上一只小奶猫低头吃碗里的 PurrFeeder 幼猫粮', 2);
INSERT INTO public.product_images VALUES (81, 26, 'images/story/p26-detail.jpg', '细小圆润的幼猫粮颗粒微距特写', 3);
INSERT INTO public.product_images VALUES (82, 27, 'images/story/p27-scene.jpg', '明亮厨房木地板上拉布拉多低头吃 PurrFeeder 成犬低敏粮', 2);
INSERT INTO public.product_images VALUES (83, 27, 'images/story/p27-detail.jpg', '成犬低敏粮颗粒细腻质感，配少量三文鱼与米粒的微距特写', 3);
INSERT INTO public.product_images VALUES (84, 28, 'images/story/p28-scene.jpg', '客厅木质茶几旁一只猫低头吃碗里混着冻干肉粒的猫零食', 2);
INSERT INTO public.product_images VALUES (85, 28, 'images/story/p28-detail.jpg', '纯肉冻干小块散落在陶瓷小碟与木质台面上的微距特写，可见肉质纤维', 3);
INSERT INTO public.product_images VALUES (86, 29, 'images/story/p29-scene.jpg', '温馨厨房浅木色地板上小型犬低头吃碗里的 PurrFeeder 犬用全价粮，旁边有牛皮纸粮袋和绿植', 2);
INSERT INTO public.product_images VALUES (87, 29, 'images/story/p29-detail.jpg', '犬用全价粮金黄颗粒的微距特写，形状均匀酥脆', 3);


--
-- Data for Name: product_variants; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.product_variants VALUES (1, 1, '深青绿', '3L', '深青绿 · 3L', 'PF-01-GREEN-3L', 89, 120, 1);
INSERT INTO public.product_variants VALUES (2, 1, '深青绿', '6L', '深青绿 · 6L', 'PF-01-GREEN-6L', 89, 80, 0);
INSERT INTO public.product_variants VALUES (3, 1, '白色', '3L', '白色 · 3L', 'PF-01-WHITE-3L', 89, 60, 0);
INSERT INTO public.product_variants VALUES (4, 1, '白色', '6L', '白色 · 6L', 'PF-01-WHITE-6L', 89, 45, 0);
INSERT INTO public.product_variants VALUES (5, 2, '', '', '', 'PF-002', 119, 64, 1);
INSERT INTO public.product_variants VALUES (6, 3, '', '', '', 'PF-003', 109, 38, 1);
INSERT INTO public.product_variants VALUES (7, 4, '', '', '', 'PF-004', 139, 52, 1);
INSERT INTO public.product_variants VALUES (8, 5, '', '', '', 'PF-005', 169, 17, 1);
INSERT INTO public.product_variants VALUES (9, 6, '', '', '', 'PF-006', 79, 9, 1);
INSERT INTO public.product_variants VALUES (10, 7, '', '', '', 'PF-007', 189, 0, 1);
INSERT INTO public.product_variants VALUES (11, 8, '', '', '', 'PF-008', 149, 41, 1);
INSERT INTO public.product_variants VALUES (12, 9, '', '', '', 'PF-009', 99, 73, 1);
INSERT INTO public.product_variants VALUES (13, 10, '', '', '', 'PF-010', 199, 12, 1);
INSERT INTO public.product_variants VALUES (14, 11, '', '', '', 'PF-011', 69, 88, 1);
INSERT INTO public.product_variants VALUES (15, 12, '', '', '', 'PF-012', 179, 60, 1);
INSERT INTO public.product_variants VALUES (16, 13, '', '', '', 'PF-013', 129, 46, 1);
INSERT INTO public.product_variants VALUES (17, 14, '', '', '', 'PF-014', 159, 35, 1);
INSERT INTO public.product_variants VALUES (18, 15, '', '', '', 'PF-015', 59, 95, 1);
INSERT INTO public.product_variants VALUES (19, 16, '', '', '', 'PF-016', 29, 100, 1);
INSERT INTO public.product_variants VALUES (20, 17, '', '', '', 'PF-017', 19, 100, 1);
INSERT INTO public.product_variants VALUES (21, 18, '', '', '', 'PF-018', 9, 100, 1);
INSERT INTO public.product_variants VALUES (22, 19, '', '', '', 'PF-019', 19, 100, 1);
INSERT INTO public.product_variants VALUES (23, 20, '', '', '', 'PF-020', 15, 100, 1);
INSERT INTO public.product_variants VALUES (24, 21, '', '', '', 'PF-021', 12, 100, 1);
INSERT INTO public.product_variants VALUES (25, 22, '', '', '', 'PF-022', 25, 100, 1);
INSERT INTO public.product_variants VALUES (26, 23, '', '', '', 'PF-023', 15, 100, 1);
INSERT INTO public.product_variants VALUES (27, 24, '', '', '', 'PF-024', 39, 100, 1);
INSERT INTO public.product_variants VALUES (28, 25, '', '', '', 'PF-025', 55, 100, 1);
INSERT INTO public.product_variants VALUES (29, 26, '', '', '', 'PF-026', 24, 100, 1);
INSERT INTO public.product_variants VALUES (30, 27, '', '', '', 'PF-027', 45, 100, 1);
INSERT INTO public.product_variants VALUES (31, 28, '', '', '', 'PF-028', 16, 100, 1);
INSERT INTO public.product_variants VALUES (32, 29, '', '', '', 'PF-029', 19, 100, 1);


--
-- Data for Name: products; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.products VALUES (1, 'main', 'PurrFeeder 智能喂食器 标准款', 'PurrFeeder Smart Feeder Standard', 89, 109, 'images/product_1.png', 3200, 3, '通用', '多宠', '5L 以上', 4.9, '早鸟价', '热销 No.1 · 早鸟价', 'AI 识别每只宠物，远程记录进食量；5L 双重密封粮仓、静音电机与防卡粮结构。', 'AI recognizes each pet and logs intake remotely; 5L double-sealed food bin, silent motor and anti-jam structure.', 'Early bird', 'Best Seller No.1 · Early Bird', 120, 1, 0, 1, 0);
INSERT INTO public.products VALUES (2, 'main', 'PurrFeeder 智能喂食器 静音款', 'PurrFeeder Smart Feeder Silent', 119, 139, 'images/product_1_silent.jpg', 2800, 5, '通用', '多宠', '3-5L', 4.9, '', '', '低噪电机与吸音结构，运行声音低于 35 分贝，适合放在卧室。', 'Low-noise motor and sound-absorbing structure, runs under 35 dB—ideal for bedrooms.', '', '', 64, 0, 0, 1, 0);
INSERT INTO public.products VALUES (3, 'main', 'PurrFeeder 智能喂食器 猫用款', 'PurrFeeder Smart Feeder Cat', 109, 129, 'images/product_1_cat.jpg', 2500, 2, '猫', '单宠', '3L 以下', 4.7, '', '', '小份量定时出粮，猫耳造型与防抢食单碗设计，适合单猫家庭。', 'Small-portion scheduled feeding with cat-ear design and single anti-scavenging bowl for single-cat homes.', '', '', 38, 0, 0, 1, 0);
INSERT INTO public.products VALUES (4, 'main', 'PurrFeeder 智能喂食器 犬用款', 'PurrFeeder Smart Feeder Dog', 139, NULL, 'images/product_1_dog.jpg', 2100, 4, '狗', '单宠', '3-5L', 4.8, '', '', '加大出粮口与宽体双碗，适合中型犬和进食速度快的狗狗。', 'Larger outlet and wide twin bowls, suitable for medium dogs and fast eaters.', '', '', 52, 0, 0, 1, 0);
INSERT INTO public.products VALUES (5, 'main', 'PurrFeeder 智能喂食器 大容量款', 'PurrFeeder Smart Feeder Large', 169, 189, 'images/product_1_large.jpg', 1800, 1, '通用', '多宠', '5L 以上', 4.9, '', '', '加高粮仓与更大储量，多宠家庭或长时间外出更省心。', 'Taller food bin and larger capacity—peace of mind for multi-pet homes or long trips.', '', '', 17, 0, 0, 1, 0);
INSERT INTO public.products VALUES (6, 'main', 'PurrFeeder 智能喂食器 迷你款', 'PurrFeeder Smart Feeder Mini', 79, 99, 'images/product_1_cat.jpg', 1700, 6, '猫', '单宠', '3L 以下', 4.7, '', '', '紧凑机身，小户型友好，适合单只猫或小型犬。', 'Compact body, apartment-friendly, ideal for a single cat or small dog.', '', '', 9, 0, 0, 1, 0);
INSERT INTO public.products VALUES (7, 'main', 'PurrFeeder 智能喂食器 Pro 款', 'PurrFeeder Smart Feeder Pro', 189, NULL, 'images/product_1_large.jpg', 1600, 7, '通用', '多宠', '5L 以上', 4.8, '', '', '大容量与双碗配置，支持多只宠物分餐。', 'Large capacity with twin bowls, supports portioned meals for multiple pets.', '', '', 0, 0, 0, 1, 0);
INSERT INTO public.products VALUES (8, 'main', 'PurrFeeder 智能喂食器 双碗款', 'PurrFeeder Smart Feeder Twin Bowl', 149, 169, 'images/product_1_dog.jpg', 1500, 8, '狗', '多宠', '5L 以上', 4.9, '', '', '不锈钢双碗设计，减少抢食，适合两只宠物同时进食。', 'Stainless steel twin bowls reduce food guarding; ideal for two pets eating together.', '', '', 41, 0, 0, 1, 0);
INSERT INTO public.products VALUES (9, 'main', 'PurrFeeder 智能喂食器 轻量款', 'PurrFeeder Smart Feeder Light', 99, NULL, 'images/product_1_silent.jpg', 1400, 9, '猫', '单宠', '3-5L', 4.7, '', '', '轻巧机身与静音出粮，搬家或旅行携带更方便。', 'Lightweight body and quiet dispensing—easy to carry when moving or traveling.', '', '', 73, 0, 0, 1, 0);
INSERT INTO public.products VALUES (10, 'main', 'PurrFeeder 智能喂食器 尊享款', 'PurrFeeder Smart Feeder Premium', 199, 229, 'images/product_1_large.jpg', 1300, 10, '通用', '多宠', '5L 以上', 4.8, '', '', '旗舰配置，带称重记录、远程补喂与多重密封。', 'Flagship setup with weight logging, remote top-up feeding and multi-layer sealing.', '', '', 12, 0, 0, 1, 0);
INSERT INTO public.products VALUES (11, 'main', 'PurrFeeder 智能喂食器 基础款', 'PurrFeeder Smart Feeder Basic', 69, NULL, 'images/product_1_dog.jpg', 1200, 11, '狗', '单宠', '3L 以下', 4.9, '', '', '基础定时定量，操作简单，首次使用智能喂食器的入门选择。', 'Basic scheduled portioning with simple operation—an entry choice for first-time smart feeder users.', '', '', 88, 0, 0, 1, 0);
INSERT INTO public.products VALUES (12, 'main', 'PurrFeeder 智能喂食器 升级款', 'PurrFeeder Smart Feeder Plus', 179, NULL, 'images/product_1_silent.jpg', 1100, 12, '通用', '多宠', '3-5L', 4.7, '', '已停产', '升级防潮粮仓与静音电机，兼顾单宠和多宠家庭。', 'Upgraded moisture-proof food bin and silent motor for both single- and multi-pet homes.', '', '', 60, 0, 0, 0, 0);
INSERT INTO public.products VALUES (13, 'main', 'PurrFeeder 智能喂食器 小型犬款', 'PurrFeeder Smart Feeder Small Dog', 129, NULL, 'images/product_1_dog.jpg', 1000, 13, '狗', '单宠', '3-5L', 4.8, '', '仅限存量', '小颗粒出粮口，适合小型犬和幼犬。', 'Small-kibble outlet, suitable for small dogs and puppies.', '', '', 46, 0, 0, 0, 0);
INSERT INTO public.products VALUES (14, 'main', 'PurrFeeder 智能喂食器 双猫款', 'PurrFeeder Smart Feeder Twin Cat', 159, NULL, 'images/product_1_cat.jpg', 900, 14, '猫', '多宠', '5L 以上', 4.9, '', '', '双猫分碗与独立定量，解决抢食和偷吃问题。', 'Twin bowls and independent portioning for two cats—solves food guarding and stealing.', '', '', 35, 0, 0, 1, 0);
INSERT INTO public.products VALUES (15, 'main', 'PurrFeeder 智能喂食器 入门款', 'PurrFeeder Smart Feeder Entry', 59, NULL, 'images/product_1_cat.jpg', 800, 15, '通用', '单宠', '3L 以下', 4.7, '', '', '入门价位，支持定时定量出粮，适合预算有限的新手。', 'Entry-level price with scheduled portion control—ideal for budget-conscious beginners.', '', '', 95, 0, 0, 0, 0);
INSERT INTO public.products VALUES (16, 'parts', '不锈钢双碗配件', 'Stainless Steel Twin Bowl', 29, NULL, 'images/product_2.png', 2600, 4, '通用', '多宠', '3L 以下', 4.8, '', '多宠必备', '304 不锈钢双碗，可替换原装食盆，多宠分碗不抢食。', '304 stainless steel twin bowls replace the original bowl; no more food guarding in multi-pet homes.', '', 'Multi-pet essential', 100, 1, 1, 1, 0);
INSERT INTO public.products VALUES (17, 'parts', '陶瓷慢食碗', 'Ceramic Slow Feeder Bowl', 19, NULL, 'images/product_3.png', 2300, 8, '狗', '单宠', '3L 以下', 4.9, '', '慢食护胃', '陶瓷慢食凸点设计，延长进食时间，减少狼吞虎咽。', 'Ceramic slow-feeder bumps extend mealtime and reduce gulping.', '', 'Slow feeding', 100, 1, 0, 1, 0);
INSERT INTO public.products VALUES (18, 'parts', '喂食器量杯勺', 'Measuring Scoop', 9, NULL, 'images/acc-scoop.png', 2100, 2, '通用', '单宠', '3L 以下', 4.7, '', '', '精准取粮量勺，转换粮仓或日常补粮都不脏手。', 'Precise scoop; keep your hands clean when refilling or switching the food bin.', '', '', 100, 0, 1, 1, 0);
INSERT INTO public.products VALUES (19, 'parts', '防潮干燥储粮桶', 'Sealed Food Storage Bin', 19, NULL, 'images/acc-bin.png', 1900, 6, '通用', '多宠', '3L 以下', 4.8, '', '', '密封防潮储粮桶，搭配干燥剂保持粮食新鲜。', 'Sealed moisture-proof food storage bin; pair with desiccant to keep kibble fresh.', '', '', 100, 0, 1, 1, 0);
INSERT INTO public.products VALUES (20, 'parts', '清洁刷与量勺套装', 'Cleaning Brush & Scoop Kit', 15, NULL, 'images/product_4.png', 1500, 11, '通用', '单宠', '3L 以下', 4.9, '', '', '拆洗喂食器的专用清洁刷与量勺套装。', 'Dedicated cleaning brush and scoop kit for taking apart and washing the feeder.', '', '', 100, 0, 0, 1, 0);
INSERT INTO public.products VALUES (21, 'parts', '304 不锈钢食碗', '304 Stainless Steel Bowl', 12, NULL, 'images/acc-bowl.png', 1300, 13, '猫', '单宠', '3L 以下', 4.7, '', '', '食品级 304 不锈钢单碗，易清洗、不易滋生细菌。', 'Food-grade 304 stainless steel single bowl—easy to clean and resistant to bacteria.', '', '', 100, 0, 0, 1, 0);
INSERT INTO public.products VALUES (22, 'parts', '不锈钢双碗替换装', 'Replacement Twin Bowl Set', 25, NULL, 'images/product_2.png', 1100, 15, '通用', '多宠', '3L 以下', 4.8, '', '', '双碗替换装，旧碗老化或想换新时直接替换。', 'Twin-bowl replacement set—swap directly when old bowls wear out or you want a fresh look.', '', '', 100, 0, 0, 1, 0);
INSERT INTO public.products VALUES (23, 'parts', '陶瓷碗替换装', 'Replacement Ceramic Bowl', 15, NULL, 'images/product_3.png', 900, 17, '狗', '多宠', '3L 以下', 4.9, '', '', '陶瓷食盆替换装，重量更稳，不易被推动。', 'Ceramic bowl replacement—heavier and more stable, hard to push around.', '', '', 100, 0, 0, 1, 0);
INSERT INTO public.products VALUES (24, 'consumables', '无谷全价猫粮 2kg', 'Grain-free Cat Food 2kg', 39, NULL, 'images/product_5.png', 3400, 5, '猫', '单宠', '3L 以下', 4.7, '', '日常口粮', '无谷配方全价猫粮，颗粒大小适合搭配自动喂食器。', 'Grain-free complete cat food; kibble size fits automatic feeders.', '', 'Daily kibble', 100, 1, 0, 1, 0);
INSERT INTO public.products VALUES (25, 'consumables', '冻干混合狗粮 5kg', 'Freeze-dried Dog Food 5kg', 55, NULL, 'images/product_5.png', 2900, 9, '狗', '多宠', '5L 以上', 4.8, '', '', '冻干搭配干粮，适口性好，大包装适合多狗家庭。', 'Freeze-dried pieces mixed with dry kibble; great palatability, bulk pack for multi-dog homes.', '', '', 100, 0, 0, 1, 0);
INSERT INTO public.products VALUES (26, 'consumables', '幼猫营养粮 1.5kg', 'Kitten Nutrition Food 1.5kg', 24, NULL, 'images/product_3.png', 2400, 12, '猫', '单宠', '3L 以下', 4.9, '', '', '幼猫成长配方，小颗粒易咀嚼，营养均衡。', 'Kitten growth formula with small, easy-to-chew kibble and balanced nutrition.', '', '', 100, 0, 0, 1, 0);
INSERT INTO public.products VALUES (27, 'consumables', '成犬低敏粮 3kg', 'Adult Dog Hypoallergenic Food 3kg', 45, NULL, 'images/product_5.png', 2000, 14, '狗', '多宠', '3-5L', 4.7, '', '', '成犬低敏配方，减少常见过敏原，适合肠胃敏感的狗狗。', 'Adult dog hypoallergenic formula reduces common allergens—suitable for sensitive stomachs.', '', '', 100, 0, 0, 1, 0);
INSERT INTO public.products VALUES (28, 'consumables', '猫零食冻干 500g', 'Freeze-dried Cat Treats 500g', 16, NULL, 'images/product_5.png', 1700, 16, '猫', '多宠', '3L 以下', 4.8, '', '', '纯肉冻干零食，可作训练奖励或拌粮增味。', 'Pure meat freeze-dried treats for training rewards or as a meal topper.', '', '', 100, 0, 0, 1, 0);
INSERT INTO public.products VALUES (29, 'consumables', '犬用全价粮 1.5kg', 'Complete Dog Food 1.5kg', 19, NULL, 'images/product_3.png', 1400, 18, '狗', '单宠', '3L 以下', 4.9, '', '', '犬用全价干粮，小包装方便尝试和日常搭配。', 'Complete dry dog food in a handy small pack for trying and daily mixing.', '', '', 100, 0, 0, 1, 0);


--
-- Data for Name: returns; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.returns VALUES (1, 'RT20261225-001', 2, 1, '退货', '尺寸不合适，申请退货', '待审核', '', '', '', '2026-12-30 09:24:40');
INSERT INTO public.returns VALUES (2, 'RT20261225-002', 3, 2, '换货', '配件有划痕，申请换货', '已通过', '', '', '', '2026-12-30 09:24:40');
INSERT INTO public.returns VALUES (3, 'RT20261225-003', 4, 3, '保修', '使用一个月后不出粮，协商退款', '已退款', '', '', '', '2026-12-30 09:24:40');
INSERT INTO public.returns VALUES (4, 'RT20261225-004', 5, 4, '退货', '超出 30 天无理由退货期限', '已驳回', '', '', '', '2026-12-30 09:24:40');
INSERT INTO public.returns VALUES (5, 'RT20261225-005', 3, 6, '换货', '颜色与下单不一致，申请换货', '待审核', '', '', '', '2026-12-30 09:24:40');


--
-- Data for Name: reviews; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.reviews VALUES (1, 1, '陈小姐', '陈', '三只英短 · 上海', 5, '三只猫一直不知道谁吃得多，装了两周终于抓到元凶——橘猫每天偷偷加餐两次。现在按体重分配，胖的那只已经瘦了 0.4kg。', 'With three British Shorthairs I never knew who ate how much. Two weeks after installing it, I finally caught the culprit—the orange cat was sneaking two extra meals a day. Now portions are split by weight and the chubby one has lost 0.4 kg.', '3 British Shorthairs · Shanghai', '已购 3L 深青绿', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (2, 1, '林先生', '林', '两只布偶 · 厦门', 4, '出差一周最放心这台。每天手机上看谁吃了、吃了几克，粮快没了会提醒，回来猫一点没瘦，碗里也没结块。', 'Safest week-long business trip ever. I could check on my phone who ate and how many grams, got a low-food alert, and came home to cats that hadn''t lost weight and a bowl with no clumps.', '2 Ragdolls · Xiamen', '已购 6L 白色', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (3, 1, '周女士', '周', '一只缅因 · 杭州', 5, '密封做得很扎实，以前粮放半个月就有味道，现在一个月还是脆的。出粮声音很小，半夜不会被吵醒。', 'The sealing is solid—kibble used to smell after half a month, now it''s still crisp after a month. Dispensing is very quiet; no more waking up at midnight.', '1 Maine Coon · Hangzhou', '已购 3L 白色', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (4, 2, '张女士', '张', '得克萨斯州 · 美国', 5, '放在卧室用了两周，半夜出粮几乎听不到声音，浅眠也不怕被吵醒。', 'Two weeks in the bedroom—night dispensing is nearly silent and never wakes me up.', 'Texas · USA', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (5, 2, '李先生', '李', '安大略省 · 加拿大', 4, '两只猫听到轻微的出粮声就会跑过来，机器本身很安静，不会吵到楼下。', 'Both cats trot over at the soft dispensing sound, while the machine itself stays quiet enough not to disturb downstairs.', 'Ontario · Canada', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (6, 3, '赵女士', '赵', '伦敦 · 英国', 5, '家里橘猫胃口小，小份量一次出 5g 刚刚好，猫耳造型放客厅很好看。', 'My orange cat eats little, so 5 g portions are just right—and the cat-ear design looks great in the living room.', 'London · UK', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (7, 3, '孙先生', '孙', '安大略省 · 加拿大', 4, '给闺女养的小猫买的，单碗防抢食真的有用，不会再把头埋进粮堆里猛吃。', 'Bought it for my daughter''s kitten—the anti-gorging bowl really works and she no longer buries her head in the kibble.', 'Ontario · Canada', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (8, 4, '高先生', '高', '墨尔本 · 澳大利亚', 5, '中型犬终于不会被卡粮了，加大出粮口很顺，宽体双碗喝水吃粮都够用。', 'Finally no jams for my medium dog: the wider outlet flows smoothly and the wide twin bowls hold both meals and water.', 'Melbourne · Australia', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (9, 4, '何女士', '何', '巴黎 · 法国', 4, '我家拉布拉多吃饭特别急，换了宽口这台之后出粮速度刚好，不会呛着。', 'My Lab gulps his food; with the wider outlet the pace is just right and he no longer chokes.', 'Paris · France', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (10, 7, '张女士', '张', '得克萨斯州 · 美国', 5, '三只狗分两个碗吃，Pro 的双碗分餐很省心，大容量一天补一次粮就够了。', 'Three dogs share two bowls; the Pro''s split feeding is hassle-free and the big bin needs just one refill a day.', 'Texas · USA', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (11, 7, '周女士', '周', '多伦多 · 加拿大', 5, '比想象中能装，两只猫加一只柯基，一周只加一次粮，App 记录也很清楚。', 'Holds more than I expected—two cats and a corgi, one refill a week, and the app log is clear.', 'Toronto · Canada', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (12, 8, '黄先生', '黄', '新加坡', 5, '两只金毛之前总抢一个碗，换了这个不锈钢双碗，各吃各的不打架了。', 'My two Goldens used to fight over one bowl; with the stainless twin bowls they eat side by side in peace.', 'Singapore', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (13, 8, '赵女士', '赵', '伦敦 · 英国', 4, '双碗同时出粮很均匀，两只狗差不多同时吃完，再也不用守在旁边拉架。', 'Both bowls dispense evenly, so the dogs finish at about the same time and I no longer referee dinner.', 'London · UK', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (14, 9, '吴先生', '吴', '悉尼 · 澳大利亚', 5, '周末带猫回爸妈家，直接塞进后备箱，很轻，到了插电就能用，出粮也安静。', 'Weekend trips to my parents: it slips into the trunk, is lightweight, and works quietly as soon as it''s plugged in.', 'Sydney · Australia', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (15, 9, '高先生', '高', '墨尔本 · 澳大利亚', 4, '整机比旧款轻了不少，洗粮仓的时候单手就能拎起来，搬家带走也方便。', 'Much lighter than my old model—I lift the bin one-handed to wash it, and moving it is easy.', 'Melbourne · Australia', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (16, 10, '李先生', '李', '安大略省 · 加拿大', 5, '称重记录和远程补喂太实用了，加班晚回家在 App 点一下就能给猫加顿夜宵。', 'Weight logs and remote top-up are so useful—when I work late, one tap in the app gives the cats a midnight snack.', 'Ontario · Canada', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (17, 10, '何女士', '何', '巴黎 · 法国', 5, '密封比老款更严实，粮放了三周还是脆的，出差时远程加餐特别安心。', 'The seals are tighter than the old model—kibble stays crisp after three weeks, and remote feeding is a lifesaver on business trips.', 'Paris · France', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (18, 11, '孙先生', '孙', '安大略省 · 加拿大', 4, '父母家养了只柴犬，基础版按键大、设置简单，教了一遍老人就会用了。', 'A Shiba at my parents'' place: the Basic has big buttons and simple setup—my parents got it after one lesson.', 'Ontario · Canada', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (19, 11, '杨先生', '杨', '新南威尔士 · 澳大利亚', 4, '功能不花哨但定时定量很稳，小型犬吃早晚两顿，定好时间就不用管了。', 'No frills, but scheduled portions are reliable—my small dog''s two meals run on autopilot once set.', 'New South Wales · Australia', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (20, 12, '郑女士', '郑', '加州 · 美国', 5, '升级的防潮粮仓很给力，我们这边靠海潮气重，粮放十天依然酥脆。', 'The upgraded moisture-proof bin is great—we live by the coast and the kibble is still crisp after ten days.', 'California · USA', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (21, 12, '刘先生', '刘', '不列颠哥伦比亚 · 加拿大', 4, '电机比朋友家旧款安静很多，两只猫围着机器吃也不受影响。', 'The motor is far quieter than my friend''s older model; even with both cats by the machine it stays calm.', 'British Columbia · Canada', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (22, 13, '林女士', '林', '东京 · 日本', 5, '小颗粒出粮口不会再卡住了，家里腊肠犬的小颗粒狗粮出得很顺，吃得也香。', 'The small-kibble outlet never jams—my Dachshund''s food flows smoothly and she eats it up every time.', 'Tokyo · Japan', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (23, 13, '黄先生', '黄', '新加坡', 4, '刚断奶的小狗也能用，出粮口小，不会一次倒出一大堆把它吓到。', 'Works for our newly weaned puppy: the small outlet means no avalanche of kibble to scare him.', 'Singapore', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (24, 14, '赵女士', '赵', '伦敦 · 英国', 5, '两只猫终于不用隔开喂了，左右碗独立定量，胖的少吃瘦的多吃可以自己设。', 'My two cats no longer eat behind closed doors—each bowl portions independently, so the thin one gets more and the chubby one gets less.', 'London · UK', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (25, 14, '周女士', '周', '多伦多 · 加拿大', 5, '老大以前总是偷吃小的那份，双猫款两个碗分开出粮后，这种问题再也没有了。', 'The older cat used to steal the kitten''s share; since each bowl dispenses separately, that''s over.', 'Toronto · Canada', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (26, 15, '吴先生', '吴', '悉尼 · 澳大利亚', 4, '第一台喂食器不想花太多，入门款完全够用，定时定量很准，性价比很高。', 'Didn''t want to spend much on a first feeder; the entry model does the job with accurate portions and great value.', 'Sydney · Australia', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (27, 15, '孙女士', '孙', '温哥华 · 加拿大', 4, '学生党养猫预算有限，这台该有的功能都有，出门上课也不怕猫饿着。', 'A student budget—this one has everything I need and I never worry my cat goes hungry during class.', 'Vancouver · Canada', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (28, 16, '刘先生', '刘', '不列颠哥伦比亚 · 加拿大', 5, '原装碗换成这对 304 不锈钢双碗后，两只猫各占一边，抢食明显少了。', 'Swapping the stock bowl for these 304 stainless twin bowls gave each cat a side—far less food guarding.', 'British Columbia · Canada', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (29, 16, '林女士', '林', '东京 · 日本', 4, '不锈钢很厚实，没有异味，拆下来洗也方便，装回机器卡得很稳。', 'The steel is thick with no smell, washes easily, and clicks back onto the machine firmly.', 'Tokyo · Japan', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (30, 19, '黄先生', '黄', '新加坡', 5, '新加坡天天潮湿，把半袋猫粮倒进储粮桶，加两包干燥剂，一周后还是脆的。', 'Singapore is humid year-round; half a bag of kibble in the bin with two desiccant packs is still crisp a week later.', 'Singapore', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (31, 19, '赵女士', '赵', '伦敦 · 英国', 4, '密封圈很紧，装满粮也不会有柜子里的怪味，桶身还能叠放两个省空间。', 'The seal is tight—no funky smell in the cupboard even when full—and two bins stack to save space.', 'London · UK', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (32, 20, '孙先生', '孙', '安大略省 · 加拿大', 5, '专用刷的细头正好伸进出粮口，缝隙里的残渣和小油垢都能刷出来。', 'The narrow brush head reaches right into the dispensing chute and clears out crumbs and greasy residue.', 'Ontario · Canada', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (33, 20, '何女士', '何', '巴黎 · 法国', 4, '拆洗喂食器的三件套很齐全，量勺还能当刮勺用，用完挂起来也不占地方。', 'The three-piece kit has everything for a full teardown; the scoop doubles as a scraper and hangs out of the way.', 'Paris · France', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (34, 21, '周女士', '周', '多伦多 · 加拿大', 5, '单碗替换很方便，食品级 304 没有塑料味，猫吃湿粮后一冲就干净。', 'Easy single-bowl swap: the food-grade 304 has no plastic taste and rinses clean after wet food.', 'Toronto · Canada', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (35, 21, '吴先生', '吴', '悉尼 · 澳大利亚', 4, '碗沿圆润不割嘴，我家猫不怕胡子被碰到，喝水也换成这个碗了。', 'The rounded rim doesn''t scrape his mouth—my cat no longer shies away, and I use it for water too.', 'Sydney · Australia', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (36, 22, '郑女士', '郑', '加州 · 美国', 5, '用了大半年的双碗边上有划痕，直接买替换装换上，严丝合缝跟新机一样。', 'After half a year the old twin bowls were scratched; the replacement set fits seamlessly and looks brand new.', 'California · USA', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (37, 22, '马先生', '马', '多伦多 · 加拿大', 4, '替换装和原装的尺寸一模一样，卡扣一按就装好，两只狗轮流吃也不串味。', 'The replacements match the originals exactly—clicks in with one press and no lingering smell between the two dogs'' turns.', 'Toronto · Canada', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (38, 23, '杨先生', '杨', '新南威尔士 · 澳大利亚', 5, '陶瓷碗比塑料碗重，狗吃饭拱来拱去碗也不会满屋跑，替换装价格也实惠。', 'Ceramic is heavier than plastic—no more bowls skidding across the floor while my dog roots around, and the price is fair.', 'New South Wales · Australia', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (39, 23, '孙女士', '孙', '温哥华 · 加拿大', 4, '家里两个陶瓷碗被摔了一个，买这个替换装正好配对，釉面光滑好清洗。', 'One of our ceramic bowls broke; this replacement made a matching pair again, with a smooth, easy-to-wash glaze.', 'Vancouver · Canada', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (40, 24, '王女士', '王', '加州 · 美国', 5, '无谷配方吃了一段时间软便少了，颗粒大小和喂食器出粮口刚好匹配。', 'On this grain-free formula her stomach settled down, and the kibble size fits the feeder outlet perfectly.', 'California · USA', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (41, 24, '李先生', '李', '安大略省 · 加拿大', 4, '2kg 一袋正好装满粮仓，颗粒不碎也不起粉，粮碗底都没什么渣。', 'One 2 kg bag fills the bin neatly—barely any broken pieces or dust at the bottom of the bowl.', 'Ontario · Canada', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (42, 27, '张女士', '张', '得克萨斯州 · 美国', 5, '家里柯基肠胃敏感，一换粮就软便，换成低敏配方后两周肚子就稳定了。', 'My Corgi has a sensitive gut and gets loose stools with any new food; two weeks on this hypoallergenic formula settled things.', 'Texas · USA', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (43, 27, '高先生', '高', '墨尔本 · 澳大利亚', 4, '配料表干净，没有乱七八糟的添加，两只成犬吃了没出现挠痒过敏的情况。', 'Clean ingredient list with nothing odd—neither adult dog has shown any itching or allergies.', 'Melbourne · Australia', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (44, 28, '杨先生', '杨', '新南威尔士 · 澳大利亚', 5, '纯肉冻干掰开能看到肉丝，拿来做训练奖励，两只猫坐下握手学得飞快。', 'Pure meat—you can see the fibers when you break it—and my two cats learned sit and shake in no time as treats.', 'New South Wales · Australia', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (45, 28, '何女士', '何', '巴黎 · 法国', 4, '捏碎撒在猫粮上，挑食的那只立刻埋头吃光，500g 一大袋能吃很久。', 'Crumbled over kibble, even my picky eater dives right in—the 500 g bag lasts ages.', 'Paris · France', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (46, 29, '孙先生', '孙', '安大略省 · 加拿大', 5, '1.5kg 小包装正好先给狗试试，颗粒大小适合小狗嚼，吃完没有泪痕和异味。', 'The 1.5 kg pack is perfect for trying first—the kibble size suits my small dog and no tear stains or bad breath.', 'Ontario · Canada', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (47, 29, '林女士', '林', '东京 · 日本', 4, '小包装方便囤，日期很新鲜，拌着喂食器出的粮一起喂，狗碗每天舔得干干净净。', 'Handy small packs with fresh dates—paired with the feeder''s portions, the bowl gets licked clean daily.', 'Tokyo · Japan', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (48, 26, '黄先生', '黄', '新加坡', 4, '两个多月的小猫咬得动，颗粒很小，便便也成型，就是泡温水化开得比较慢，得提前十分钟泡。', 'Our two-month-old kitten chews it easily—tiny kibble and solid stools—but it dissolves slowly in warm water, so I have to soak it ten minutes ahead.', 'Singapore', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (49, 26, '周女士', '周', '多伦多 · 加拿大', 5, '刚接回家的小奶猫一直吃这款，1.5kg 吃完一袋明显重了一圈，毛也顺滑。', 'Our newly adopted kitten has been on this since day one; after one 1.5 kg bag she''s visibly heavier with a silky coat.', 'Toronto · Canada', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (50, 18, '郑女士', '郑', '加州 · 美国', 4, '量杯刻度很清楚，一勺正好是一天两顿的量，就是只有半勺和整勺两档刻度，想精确到克还得自己估，整体还算实用。', 'The markings are clear—one scoop is exactly two meals—but it only marks half and full scoops, so anything finer has to be eyeballed; still practical overall.', 'California · USA', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (51, 18, '杨先生', '杨', '新南威尔士 · 澳大利亚', 4, '十几块的小东西意外好用，手柄长，伸进粮袋底下舀粮也不会弄脏手腕。', 'A cheap little gadget that''s surprisingly handy: the long handle reaches the bottom of the bag without dirtying my wrists.', 'New South Wales · Australia', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (52, 6, '杨先生', '杨', '新南威尔士 · 澳大利亚', 5, '租房空间小，迷你版放在冰箱旁边一点不占地，出粮量对猫来说很合适。', 'Our rental is tiny; the mini fits beside the fridge without taking space, and the portions suit my cat.', 'New South Wales · Australia', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (53, 6, '吴先生', '吴', '悉尼 · 澳大利亚', 4, '住公寓养了只比熊，机身窄不占地，放玄关柜上正合适，定时出粮也准。', 'In an apartment with a Bichon: the narrow body sits neatly on the entryway cabinet, and timed portions are accurate.', 'Sydney · Australia', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (54, 25, '马先生', '马', '多伦多 · 加拿大', 5, '里面冻干块挺多的，挑食的萨摩耶现在一到饭点就守着喂食器，5kg 大袋两只狗能吃半个月。', 'Plenty of freeze-dried pieces—my picky Samoyed now waits by the feeder at mealtime, and the 5 kg bag lasts two dogs half a month.', 'Toronto · Canada', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (55, 25, '赵女士', '赵', '伦敦 · 英国', 4, '冻干和干粮混得很均匀，倒进粮仓没有结块，两只狗吃完毛色看着都亮了些。', 'The freeze-dried bits are evenly mixed, no clumps in the bin, and both dogs'' coats look shinier.', 'London · UK', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (56, 17, '张女士', '张', '得克萨斯州 · 美国', 5, '陶瓷慢食碗的凸点设计很聪明，狗一顿饭从两分钟变成七分钟，吃完还舔碗。', 'The ceramic bumps are clever—dinner went from two minutes to seven, and he still licks the bowl clean.', 'Texas · USA', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (57, 17, '高先生', '高', '墨尔本 · 澳大利亚', 4, '比我以前买的塑料慢食碗重得多，狗推不动，也不会打翻，洗起来也省事。', 'Much heavier than the plastic slow bowl I had—my dog can''t push or tip it, and cleanup is easy.', 'Melbourne · Australia', '', 0, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (58, 5, '刘先生', '刘', '不列颠哥伦比亚 · 加拿大', 5, '五只猫的家庭，加高粮仓装满能吃一周多，出门旅行也不担心它们断粮。', 'With five cats, the taller bin lasts more than a week per fill—no worry about them running out while we travel.', 'British Columbia · Canada', '', 1, 'visible', '2026-12-30 09:24:39');
INSERT INTO public.reviews VALUES (59, 5, '郑女士', '郑', '加州 · 美国', 4, '多宠家庭闭眼入，一次加满，两只猫加一只小狗吃了十天都还有剩。', 'A no-brainer for multi-pet homes—one full fill lasted ten days for two cats and a small dog with food to spare.', 'California · USA', '', 0, 'visible', '2026-12-30 09:24:39');


--
-- Data for Name: shipping_methods; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.shipping_methods VALUES (1, 'direct_us', '北美直邮 · 美国', 'Direct from North America · US', '5–7 个工作日', '5–7 business days', '$0.00（包邮）', '$0.00 (free)', '关税以目的地政策为准', 'Duties follow destination rules', 1, 1);
INSERT INTO public.shipping_methods VALUES (2, 'direct_ca', '北美直邮 · 加拿大', 'Direct from North America · Canada', '5–7 个工作日', '5–7 business days', '$0.00（包邮）', '$0.00 (free)', '关税以目的地政策为准', 'Duties follow destination rules', 2, 1);
INSERT INTO public.shipping_methods VALUES (3, 'warehouse_us', '海外仓发货 · 美国', 'Overseas warehouse · US', '2–3 个工作日', '2–3 business days', '免费', 'Free', '无关税', 'No duties', 3, 1);
INSERT INTO public.shipping_methods VALUES (4, 'warehouse_ca', '海外仓发货 · 加拿大', 'Overseas warehouse · Canada', '2–3 个工作日', '2–3 business days', '免费', 'Free', '无关税', 'No duties', 4, 1);
INSERT INTO public.shipping_methods VALUES (5, 'other', '其他国家或地区', 'Other countries & regions', '暂不支持直邮', 'Direct shipping not available yet', '—', '—', '可联系客服登记到货通知', 'Contact support to join the restock list', 5, 1);


--
-- Data for Name: subscriptions; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.subscriptions VALUES (1, 'buyer.lin@demo.purrfeeder.local', NULL, 1, '2026-12-30 09:24:40');
INSERT INTO public.subscriptions VALUES (2, 'buyer.chen@demo.purrfeeder.local', NULL, 1, '2026-12-30 09:24:40');
INSERT INTO public.subscriptions VALUES (3, 'buyer.wang@demo.purrfeeder.local', NULL, 1, '2026-12-30 09:24:40');
INSERT INTO public.subscriptions VALUES (4, 'buyer.zhao@demo.purrfeeder.local', NULL, 1, '2026-12-30 09:24:40');
INSERT INTO public.subscriptions VALUES (5, 'newsletter.fan@example.com', NULL, 1, '2026-12-30 09:24:40');


--
-- Data for Name: user_prefs; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.user_prefs VALUES (1, 1, 'paypal', 'all', 'zh', '2026-12-30 09:24:40');
INSERT INTO public.user_prefs VALUES (2, 1, 'paypal', 'all', 'zh', '2026-12-30 09:24:40');
INSERT INTO public.user_prefs VALUES (3, 1, 'paypal', 'all', 'zh', '2026-12-30 09:24:40');
INSERT INTO public.user_prefs VALUES (4, 1, 'paypal', 'all', 'zh', '2026-12-30 09:24:40');
INSERT INTO public.user_prefs VALUES (5, 1, 'paypal', 'all', 'zh', '2026-12-30 09:24:40');


--
-- Data for Name: users; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.users VALUES (1, 'admin', '管理员', 'admin@purrfeeder.com', 'scrypt:32768:8:1$g8ywvxpoAxbxmzqN$df5991dbc66f39637983059f1071fe0bf58ca5973e6afbcb1567308e3625b99d5f7690422e3810c6762226474ae7727c136bc77cb5b1ddc02bd5ba25a9d9a25e', 1, 'active', '2026-12-30 09:24:39');
INSERT INTO public.users VALUES (2, 'buyer_lin', '林小雨', 'buyer.lin@demo.purrfeeder.local', 'scrypt:32768:8:1$MJuZWtsW1EVQtnq4$fe8758e49f39db3fe8edac92590fb24a7408c1b67d8837c2b590108782e060661e3c6bd8d958d041a79ea22ab9c6613ce9b7fe58e9ce5c8095fbf3c9d0552c7c', 0, 'active', '2026-12-30 09:24:40');
INSERT INTO public.users VALUES (3, 'buyer_chen', '陈一鸣', 'buyer.chen@demo.purrfeeder.local', 'scrypt:32768:8:1$MJuZWtsW1EVQtnq4$fe8758e49f39db3fe8edac92590fb24a7408c1b67d8837c2b590108782e060661e3c6bd8d958d041a79ea22ab9c6613ce9b7fe58e9ce5c8095fbf3c9d0552c7c', 0, 'active', '2026-12-30 09:24:40');
INSERT INTO public.users VALUES (4, 'buyer_wang', '王可可', 'buyer.wang@demo.purrfeeder.local', 'scrypt:32768:8:1$MJuZWtsW1EVQtnq4$fe8758e49f39db3fe8edac92590fb24a7408c1b67d8837c2b590108782e060661e3c6bd8d958d041a79ea22ab9c6613ce9b7fe58e9ce5c8095fbf3c9d0552c7c', 0, 'active', '2026-12-30 09:24:40');
INSERT INTO public.users VALUES (5, 'buyer_zhao', '赵大宝', 'buyer.zhao@demo.purrfeeder.local', 'scrypt:32768:8:1$MJuZWtsW1EVQtnq4$fe8758e49f39db3fe8edac92590fb24a7408c1b67d8837c2b590108782e060661e3c6bd8d958d041a79ea22ab9c6613ce9b7fe58e9ce5c8095fbf3c9d0552c7c', 0, 'active', '2026-12-30 09:24:40');


--
-- Data for Name: verification_codes; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.verification_codes VALUES (1, 'buyer.lin@demo.purrfeeder.local', 'email', 'register', '482913', 1, 0, 1798619080852, '2026-12-30 09:24:40');
INSERT INTO public.verification_codes VALUES (2, 'buyer.chen@demo.purrfeeder.local', 'email', 'register', '735106', 1, 0, 1798619080852, '2026-12-30 09:24:40');
INSERT INTO public.verification_codes VALUES (3, 'buyer.wang@demo.purrfeeder.local', 'email', 'reset', '902451', 1, 0, 1798619080852, '2026-12-30 09:24:40');
INSERT INTO public.verification_codes VALUES (4, 'buyer.zhao@demo.purrfeeder.local', 'email', 'login', '114820', 1, 0, 1798619080852, '2026-12-30 09:24:40');
INSERT INTO public.verification_codes VALUES (5, '+1 555 010 1001', 'sms', 'login', '668204', 1, 0, 1798619080852, '2026-12-30 09:24:40');


--
-- Name: addresses_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.addresses_id_seq', 5, true);


--
-- Name: banners_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.banners_id_seq', 5, true);


--
-- Name: cart_items_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.cart_items_id_seq', 5, true);


--
-- Name: carts_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.carts_id_seq', 6, true);


--
-- Name: events_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.events_id_seq', 5, true);


--
-- Name: faqs_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.faqs_id_seq', 9, true);


--
-- Name: order_items_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.order_items_id_seq', 6, true);


--
-- Name: orders_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.orders_id_seq', 6, true);


--
-- Name: product_images_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.product_images_id_seq', 87, true);


--
-- Name: product_variants_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.product_variants_id_seq', 32, true);


--
-- Name: returns_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.returns_id_seq', 5, true);


--
-- Name: reviews_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.reviews_id_seq', 59, true);


--
-- Name: shipping_methods_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.shipping_methods_id_seq', 5, true);


--
-- Name: subscriptions_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.subscriptions_id_seq', 5, true);


--
-- Name: users_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.users_id_seq', 5, true);


--
-- Name: verification_codes_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.verification_codes_id_seq', 5, true);


--
-- Name: addresses addresses_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.addresses
    ADD CONSTRAINT addresses_pkey PRIMARY KEY (id);


--
-- Name: addresses addresses_user_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.addresses
    ADD CONSTRAINT addresses_user_id_key UNIQUE (user_id);


--
-- Name: banners banners_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.banners
    ADD CONSTRAINT banners_pkey PRIMARY KEY (id);


--
-- Name: cart_items cart_items_cart_id_product_id_variant_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cart_items
    ADD CONSTRAINT cart_items_cart_id_product_id_variant_key UNIQUE (cart_id, product_id, variant);


--
-- Name: cart_items cart_items_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cart_items
    ADD CONSTRAINT cart_items_pkey PRIMARY KEY (id);


--
-- Name: carts carts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.carts
    ADD CONSTRAINT carts_pkey PRIMARY KEY (id);


--
-- Name: carts carts_session_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.carts
    ADD CONSTRAINT carts_session_key_key UNIQUE (session_key);


--
-- Name: carts carts_user_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.carts
    ADD CONSTRAINT carts_user_id_key UNIQUE (user_id);


--
-- Name: categories categories_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.categories
    ADD CONSTRAINT categories_pkey PRIMARY KEY (slug);


--
-- Name: coupons coupons_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.coupons
    ADD CONSTRAINT coupons_pkey PRIMARY KEY (code);


--
-- Name: events events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.events
    ADD CONSTRAINT events_pkey PRIMARY KEY (id);


--
-- Name: faqs faqs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.faqs
    ADD CONSTRAINT faqs_pkey PRIMARY KEY (id);


--
-- Name: order_items order_items_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.order_items
    ADD CONSTRAINT order_items_pkey PRIMARY KEY (id);


--
-- Name: orders orders_order_no_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.orders
    ADD CONSTRAINT orders_order_no_key UNIQUE (order_no);


--
-- Name: orders orders_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.orders
    ADD CONSTRAINT orders_pkey PRIMARY KEY (id);


--
-- Name: product_images product_images_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.product_images
    ADD CONSTRAINT product_images_pkey PRIMARY KEY (id);


--
-- Name: product_variants product_variants_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.product_variants
    ADD CONSTRAINT product_variants_pkey PRIMARY KEY (id);


--
-- Name: product_variants product_variants_sku_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.product_variants
    ADD CONSTRAINT product_variants_sku_key UNIQUE (sku);


--
-- Name: products products_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.products
    ADD CONSTRAINT products_pkey PRIMARY KEY (id);


--
-- Name: returns returns_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.returns
    ADD CONSTRAINT returns_pkey PRIMARY KEY (id);


--
-- Name: returns returns_return_no_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.returns
    ADD CONSTRAINT returns_return_no_key UNIQUE (return_no);


--
-- Name: reviews reviews_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reviews
    ADD CONSTRAINT reviews_pkey PRIMARY KEY (id);


--
-- Name: shipping_methods shipping_methods_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.shipping_methods
    ADD CONSTRAINT shipping_methods_code_key UNIQUE (code);


--
-- Name: shipping_methods shipping_methods_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.shipping_methods
    ADD CONSTRAINT shipping_methods_pkey PRIMARY KEY (id);


--
-- Name: subscriptions subscriptions_email_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.subscriptions
    ADD CONSTRAINT subscriptions_email_key UNIQUE (email);


--
-- Name: subscriptions subscriptions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.subscriptions
    ADD CONSTRAINT subscriptions_pkey PRIMARY KEY (id);


--
-- Name: user_prefs user_prefs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_prefs
    ADD CONSTRAINT user_prefs_pkey PRIMARY KEY (user_id);


--
-- Name: users users_email_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_email_key UNIQUE (email);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: users users_username_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_username_key UNIQUE (username);


--
-- Name: verification_codes verification_codes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.verification_codes
    ADD CONSTRAINT verification_codes_pkey PRIMARY KEY (id);


--
-- Name: idx_cart_items_cart; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_cart_items_cart ON public.cart_items USING btree (cart_id);


--
-- Name: idx_faqs_category; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_faqs_category ON public.faqs USING btree (category, sort_order);


--
-- Name: idx_orders_email; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_orders_email ON public.orders USING btree (email);


--
-- Name: idx_orders_user; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_orders_user ON public.orders USING btree (user_id);


--
-- Name: idx_products_category; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_products_category ON public.products USING btree (category);


--
-- Name: idx_returns_user; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_returns_user ON public.returns USING btree (user_id);


--
-- Name: idx_reviews_product; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_reviews_product ON public.reviews USING btree (product_id);


--
-- Name: idx_verification_lookup; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_verification_lookup ON public.verification_codes USING btree (target, channel, purpose, used);


--
-- Name: addresses addresses_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.addresses
    ADD CONSTRAINT addresses_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: cart_items cart_items_cart_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cart_items
    ADD CONSTRAINT cart_items_cart_id_fkey FOREIGN KEY (cart_id) REFERENCES public.carts(id) ON DELETE CASCADE;


--
-- Name: cart_items cart_items_product_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cart_items
    ADD CONSTRAINT cart_items_product_id_fkey FOREIGN KEY (product_id) REFERENCES public.products(id);


--
-- Name: carts carts_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.carts
    ADD CONSTRAINT carts_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: order_items order_items_order_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.order_items
    ADD CONSTRAINT order_items_order_id_fkey FOREIGN KEY (order_id) REFERENCES public.orders(id) ON DELETE CASCADE;


--
-- Name: order_items order_items_product_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.order_items
    ADD CONSTRAINT order_items_product_id_fkey FOREIGN KEY (product_id) REFERENCES public.products(id);


--
-- Name: orders orders_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.orders
    ADD CONSTRAINT orders_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: product_images product_images_product_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.product_images
    ADD CONSTRAINT product_images_product_id_fkey FOREIGN KEY (product_id) REFERENCES public.products(id) ON DELETE CASCADE;


--
-- Name: product_variants product_variants_product_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.product_variants
    ADD CONSTRAINT product_variants_product_id_fkey FOREIGN KEY (product_id) REFERENCES public.products(id) ON DELETE CASCADE;


--
-- Name: products products_category_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.products
    ADD CONSTRAINT products_category_fkey FOREIGN KEY (category) REFERENCES public.categories(slug);


--
-- Name: returns returns_order_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.returns
    ADD CONSTRAINT returns_order_id_fkey FOREIGN KEY (order_id) REFERENCES public.orders(id) ON DELETE CASCADE;


--
-- Name: returns returns_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.returns
    ADD CONSTRAINT returns_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: reviews reviews_product_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reviews
    ADD CONSTRAINT reviews_product_id_fkey FOREIGN KEY (product_id) REFERENCES public.products(id) ON DELETE CASCADE;


--
-- Name: subscriptions subscriptions_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.subscriptions
    ADD CONSTRAINT subscriptions_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: user_prefs user_prefs_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_prefs
    ADD CONSTRAINT user_prefs_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- PostgreSQL database dump complete
--

