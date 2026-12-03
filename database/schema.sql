-- MiVote 2.0 | Fundacao multi-tenant | projeto novo, schema public vazio.
-- Execute uma unica vez no SQL Editor, como postgres. Nao executar junto com v1.
-- Os dados de sala, votos e sinais sao acessados via RPC; somente sinais via Realtime.
begin;
create schema mivote_private;
revoke all on schema mivote_private from public, anon, authenticated;
create table public.mv_tenants (
 id uuid primary key default gen_random_uuid(),
 name text not null check (length(trim(name)) between 1 and 120),
 slug text not null unique check (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$' and length(slug) <= 80),
 active boolean not null default true,
 created_at timestamptz not null default now()
);
create table public.mv_platform_admins (
 user_id uuid primary key references auth.users(id) on delete cascade,
 created_at timestamptz not null default now()
);
create table public.mv_tenant_members (
 tenant_id uuid not null references public.mv_tenants(id) on delete restrict,
 user_id uuid not null references auth.users(id) on delete cascade,
 role text not null check (role in ('admin','presenter','analyst')),
 created_at timestamptz not null default now(),
 primary key (tenant_id,user_id)
);
create index mv_tenant_members_user_idx on public.mv_tenant_members(user_id);
alter table public.mv_tenants enable row level security;
alter table public.mv_platform_admins enable row level security;
alter table public.mv_tenant_members enable row level security;
revoke all on public.mv_tenants,public.mv_platform_admins,public.mv_tenant_members from public,anon,authenticated;
-- Helpers privados: nao expostos pela API. Contas anonimas nunca administram tenants.
create function mivote_private.permanent() returns boolean language sql stable security definer set search_path='' as $$
 select exists(select 1 from auth.users u where u.id=auth.uid() and u.is_anonymous is false)
$$;
create function mivote_private.platform_admin() returns boolean language sql stable security definer set search_path='' as $$
 select mivote_private.permanent() and exists(select 1 from public.mv_platform_admins where user_id=auth.uid())
$$;
create function mivote_private.tenant_role(p_tenant uuid) returns text language sql stable security definer set search_path='' as $$
 select m.role from public.mv_tenant_members m join public.mv_tenants t on t.id=m.tenant_id
 where m.tenant_id=p_tenant and m.user_id=auth.uid() and t.active and mivote_private.permanent()
$$;
revoke all on all functions in schema mivote_private from public,anon,authenticated;
create function public.mv_context() returns jsonb language sql stable security definer set search_path='' as $$
 select jsonb_build_object('platform_admin',mivote_private.platform_admin(),'tenants',coalesce((select jsonb_agg(jsonb_build_object('id',t.id,'name',t.name,'slug',t.slug,'role',m.role) order by t.name) from public.mv_tenant_members m join public.mv_tenants t on t.id=m.tenant_id where m.user_id=auth.uid() and t.active and mivote_private.permanent()),'[]'::jsonb))
$$;
create function public.mv_tenant_create(p_name text,p_slug text) returns uuid language plpgsql security definer set search_path='' as $$
 declare tid uuid; begin
 if not mivote_private.platform_admin() then raise exception 'Acesso negado'; end if;
 insert into public.mv_tenants(name,slug) values(trim(p_name),lower(trim(p_slug))) returning id into tid;
 return tid; end $$;
create function public.mv_tenant_set_member(p_tenant uuid,p_user uuid,p_role text) returns void language plpgsql security definer set search_path='' as $$
 begin
 if not mivote_private.platform_admin() then
   if mivote_private.tenant_role(p_tenant) is distinct from 'admin' or p_user=auth.uid() or p_role is null or p_role not in ('presenter','analyst') or exists(select 1 from public.mv_tenant_members where tenant_id=p_tenant and user_id=p_user and role='admin') then raise exception 'Acesso negado'; end if;
 end if;
 if p_role is null or p_role not in ('admin','presenter','analyst') or not exists(select 1 from auth.users where id=p_user and is_anonymous is false) then raise exception 'Usuario ou papel invalido'; end if;
 -- Serializa alteracoes de papeis no tenant, inclusive a verificacao abaixo.
 perform 1 from public.mv_tenants where id=p_tenant and active for update;
 if not found then raise exception 'Organizacao indisponivel'; end if;
 if not mivote_private.platform_admin() and (mivote_private.tenant_role(p_tenant) is distinct from 'admin' or exists(select 1 from public.mv_tenant_members where tenant_id=p_tenant and user_id=p_user and role='admin')) then raise exception 'Acesso negado'; end if;
 if p_role<>'admin' and exists(select 1 from public.mv_tenant_members where tenant_id=p_tenant and user_id=p_user and role='admin') and not exists(select 1 from public.mv_tenant_members where tenant_id=p_tenant and user_id<>p_user and role='admin') then raise exception 'Mantenha pelo menos um administrador'; end if;
 insert into public.mv_tenant_members(tenant_id,user_id,role) values(p_tenant,p_user,p_role) on conflict(tenant_id,user_id) do update set role=excluded.role;
 end $$;
create function public.mv_tenant_list() returns jsonb language plpgsql stable security definer set search_path='' as $$
 begin if not mivote_private.platform_admin() then raise exception 'Acesso negado'; end if;
 return (select coalesce(jsonb_agg(jsonb_build_object('id',t.id,'name',t.name,'slug',t.slug,'active',t.active) order by t.name),'[]'::jsonb) from public.mv_tenants t); end $$;
create table public.mv_rooms(id uuid primary key default gen_random_uuid(), pin text unique not null, owner uuid not null, tenant_id uuid not null references public.mv_tenants(id) on delete restrict, title text not null, questions jsonb not null, current_index int not null default 0, phase text not null default 'lobby' check(phase in ('lobby','open','results','ended')), revision bigint not null default 0, created_at timestamptz default now());
create index mv_rooms_tenant_idx on public.mv_rooms(tenant_id,owner);
create table public.mv_members(room_id uuid references public.mv_rooms on delete cascade, user_id uuid not null, primary key(room_id,user_id));
create table public.mv_votes(room_id uuid references public.mv_rooms on delete cascade, user_id uuid not null, question_index int not null, choice int not null, primary key(room_id,user_id,question_index), foreign key(room_id,user_id) references public.mv_members(room_id,user_id) on delete cascade);
create table public.mv_signals(room_id uuid primary key references public.mv_rooms on delete cascade, revision bigint not null default 0);
alter table public.mv_rooms enable row level security;
alter table public.mv_members enable row level security;
alter table public.mv_votes enable row level security;
alter table public.mv_signals enable row level security;
revoke all on public.mv_rooms,public.mv_members,public.mv_votes,public.mv_signals from public,anon,authenticated;
create function mivote_private.can_host(p_tenant uuid,p_owner uuid) returns boolean language sql stable security definer set search_path='' as $$
 select coalesce(mivote_private.tenant_role(p_tenant)='admin' or (mivote_private.tenant_role(p_tenant)='presenter' and p_owner=auth.uid()),false)
$$;
create function mivote_private.can_report(p_tenant uuid,p_owner uuid) returns boolean language sql stable security definer set search_path='' as $$
 select mivote_private.can_host(p_tenant,p_owner) or coalesce(mivote_private.tenant_role(p_tenant)='analyst',false)
$$;
revoke all on function mivote_private.can_host(uuid,uuid),mivote_private.can_report(uuid,uuid) from public,anon,authenticated;
create function public.mv_allowed(p_room uuid) returns boolean language sql stable security definer set search_path='' as $$
 select auth.uid() is not null and exists(select 1 from public.mv_rooms r join public.mv_tenants t on t.id=r.tenant_id where r.id=p_room and t.active and (mivote_private.can_host(r.tenant_id,r.owner) or exists(select 1 from public.mv_members m where m.room_id=r.id and m.user_id=auth.uid())))
$$;
grant select on public.mv_signals to authenticated;
create policy mv_signal_read on public.mv_signals for select to authenticated using(public.mv_allowed(room_id));
alter publication supabase_realtime add table public.mv_signals;
create function public.mv_state(p_room uuid) returns jsonb language plpgsql security definer set search_path='' as $$
declare r public.mv_rooms; q jsonb; counts jsonb; host boolean; begin
 if not public.mv_allowed(p_room) then raise exception 'Sala indisponível'; end if;
 select * into r from public.mv_rooms where id=p_room;
 host:=mivote_private.can_host(r.tenant_id,r.owner);
 q:=r.questions->r.current_index;
 select coalesce(jsonb_agg((select count(*) from public.mv_votes v where v.room_id=r.id and v.question_index=r.current_index and v.choice=g.i) order by g.i),'[]'::jsonb) into counts from generate_series(0,jsonb_array_length(q->'options')-1) g(i);
 return jsonb_build_object('id',r.id,'pin',r.pin,'title',r.title,'phase',r.phase,'index',r.current_index,'length',jsonb_array_length(r.questions),'question',case when r.phase='lobby' and not host then null else q end,'counts',case when host or r.phase in ('results','ended') then counts else null end,'members',(select count(*) from public.mv_members where room_id=r.id),'answered',(select count(*) from public.mv_votes where room_id=r.id and question_index=r.current_index),'choice',(select choice from public.mv_votes where room_id=r.id and question_index=r.current_index and user_id=auth.uid()),'host',host,'tenant_id',r.tenant_id);
end $$;
create function public.mv_create(p_tenant uuid,p_title text,p_questions jsonb) returns uuid language plpgsql security definer set search_path='' as $$ declare rid uuid; code text; q jsonb; o jsonb; begin
 if not coalesce(mivote_private.tenant_role(p_tenant) in ('admin','presenter'),false) then raise exception 'Acesso negado a organizacao'; end if;
 if p_title is null or length(trim(p_title)) not between 1 and 120 or p_questions is null or jsonb_typeof(p_questions)<>'array' or jsonb_array_length(p_questions) not between 1 and 30 then raise exception 'Enquete inválida'; end if;
 for q in select value from jsonb_array_elements(p_questions) loop
 if jsonb_typeof(q->'text') is distinct from 'string' or length(trim(q->>'text')) not between 1 and 240 or jsonb_typeof(q->'options') is distinct from 'array' or jsonb_array_length(q->'options') not between 2 and 6 then raise exception 'Pergunta inválida'; end if;
 for o in select value from jsonb_array_elements(q->'options') loop if jsonb_typeof(o)<>'string' or length(trim(o#>>'{}')) not between 1 and 120 then raise exception 'Alternativa inválida'; end if; end loop; end loop;
 for attempt in 1..20 loop code:=lpad(floor(random()*1000000)::text,6,'0'); begin insert into public.mv_rooms(pin,owner,tenant_id,title,questions) values(code,auth.uid(),p_tenant,trim(p_title),p_questions) returning id into rid; exit; exception when unique_violation then null; end; end loop;
 if rid is null then raise exception 'Não foi possível gerar PIN'; end if;
 insert into public.mv_signals(room_id) values(rid); return rid; end $$;
create function public.mv_join(p_pin text) returns uuid language plpgsql security definer set search_path='' as $$ declare r public.mv_rooms; begin
 if auth.uid() is null then raise exception 'Sessão inválida'; end if;
 select * into r from public.mv_rooms where pin=p_pin and exists(select 1 from public.mv_tenants t where t.id=mv_rooms.tenant_id and t.active) for update;
 if not found or r.phase='ended' then raise exception 'PIN inválido ou sala encerrada'; end if;
 if not mivote_private.can_host(r.tenant_id,r.owner) then insert into public.mv_members values(r.id,auth.uid()) on conflict do nothing; update public.mv_signals set revision=revision+1 where room_id=r.id; end if; return r.id; end $$;
create function public.mv_vote(p_room uuid,p_index int,p_choice int) returns void language plpgsql security definer set search_path='' as $$ declare r public.mv_rooms; begin
 select * into r from public.mv_rooms where id=p_room for update;
 if not found or not exists(select 1 from public.mv_tenants where id=r.tenant_id and active) or r.phase<>'open' or r.current_index<>p_index or p_index is null or p_choice is null or p_choice<0 or p_choice>=jsonb_array_length(r.questions->p_index->'options') then raise exception 'Votação indisponível'; end if;
 if not exists(select 1 from public.mv_members where room_id=p_room and user_id=auth.uid()) then raise exception 'Entre na sala primeiro'; end if;
 insert into public.mv_votes values(p_room,auth.uid(),p_index,p_choice);
 update public.mv_signals set revision=revision+1 where room_id=p_room; end $$;
create function public.mv_control(p_room uuid,p_action text) returns void language plpgsql security definer set search_path='' as $$ declare r public.mv_rooms; begin
 select * into r from public.mv_rooms where id=p_room and mivote_private.can_host(tenant_id,owner) for update;
 if not found then raise exception 'Acesso negado'; end if;
 if p_action='start' and r.phase='lobby' then update public.mv_rooms set phase='open' where id=r.id;
 elsif p_action='reveal' and r.phase='open' then update public.mv_rooms set phase='results' where id=r.id;
 elsif p_action='next' and r.phase='results' and r.current_index+1<jsonb_array_length(r.questions) then update public.mv_rooms set phase='open',current_index=current_index+1 where id=r.id;
 elsif p_action='end' and r.phase<>'ended' then update public.mv_rooms set phase='ended' where id=r.id;
 else raise exception 'Transição inválida'; end if;
 update public.mv_signals set revision=revision+1 where room_id=r.id; end $$;
create function public.mv_list(p_tenant uuid) returns jsonb language sql security definer set search_path='' as $$ select coalesce(jsonb_agg(jsonb_build_object('id',id,'title',title,'pin',pin,'phase',phase,'length',jsonb_array_length(questions)) order by created_at desc),'[]'::jsonb) from public.mv_rooms where tenant_id=p_tenant and mivote_private.can_report(tenant_id,owner) $$;
create function public.mv_report(p_room uuid) returns jsonb language plpgsql security definer set search_path='' as $$ declare r public.mv_rooms; result jsonb; begin select * into r from public.mv_rooms where id=p_room and mivote_private.can_report(tenant_id,owner); if not found then raise exception 'Acesso negado'; end if; select coalesce(jsonb_agg(jsonb_build_object('question',q.value->>'text','option',o.value#>>'{}','votes',(select count(*) from public.mv_votes v where v.room_id=r.id and v.question_index=q.ordinality-1 and v.choice=o.ordinality-1)) order by q.ordinality,o.ordinality),'[]'::jsonb) into result from jsonb_array_elements(r.questions) with ordinality q cross join lateral jsonb_array_elements(q.value->'options') with ordinality o; return result; end $$;
revoke execute on function public.mv_allowed(uuid),public.mv_state(uuid),public.mv_create(uuid,text,jsonb),public.mv_join(text),public.mv_vote(uuid,int,int),public.mv_control(uuid,text),public.mv_list(uuid),public.mv_report(uuid),public.mv_context(),public.mv_tenant_create(text,text),public.mv_tenant_set_member(uuid,uuid,text),public.mv_tenant_list() from public,anon;
grant execute on function public.mv_allowed(uuid),public.mv_state(uuid),public.mv_create(uuid,text,jsonb),public.mv_join(text),public.mv_vote(uuid,int,int),public.mv_control(uuid,text),public.mv_list(uuid),public.mv_report(uuid),public.mv_context(),public.mv_tenant_create(text,text),public.mv_tenant_set_member(uuid,uuid,text),public.mv_tenant_list() to authenticated;
commit;
