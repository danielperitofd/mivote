-- Execute uma vez em um projeto novo. Todas as operações de escrita passam por RPC.
begin;
create table public.mv_rooms(id uuid primary key default gen_random_uuid(), pin text unique not null, owner uuid not null, title text not null, questions jsonb not null, current_index int not null default 0, phase text not null default 'lobby' check(phase in ('lobby','open','results','ended')), revision bigint not null default 0, created_at timestamptz default now());
create table public.mv_members(room_id uuid references public.mv_rooms on delete cascade, user_id uuid not null, primary key(room_id,user_id));
create table public.mv_votes(room_id uuid references public.mv_rooms on delete cascade, user_id uuid not null, question_index int not null, choice int not null, primary key(room_id,user_id,question_index), foreign key(room_id,user_id) references public.mv_members(room_id,user_id) on delete cascade);
create table public.mv_signals(room_id uuid primary key references public.mv_rooms on delete cascade, revision bigint not null default 0);
alter table public.mv_rooms enable row level security;
alter table public.mv_members enable row level security;
alter table public.mv_votes enable row level security;
alter table public.mv_signals enable row level security;
revoke all on public.mv_rooms,public.mv_members,public.mv_votes,public.mv_signals from anon,authenticated;
create function public.mv_allowed(p_room uuid) returns boolean language sql stable security definer set search_path='' as $$ select auth.uid() is not null and (exists(select 1 from public.mv_rooms where id=p_room and owner=auth.uid()) or exists(select 1 from public.mv_members where room_id=p_room and user_id=auth.uid())) $$;
grant select on public.mv_signals to authenticated;
create policy mv_signal_read on public.mv_signals for select to authenticated using(public.mv_allowed(room_id));
alter publication supabase_realtime add table public.mv_signals;
create function public.mv_state(p_room uuid) returns jsonb language plpgsql security definer set search_path='' as $$
declare r public.mv_rooms; q jsonb; counts jsonb; begin
 if not public.mv_allowed(p_room) then raise exception 'Sala indisponível'; end if;
 select * into r from public.mv_rooms where id=p_room;
 q:=r.questions->r.current_index;
 select coalesce(jsonb_agg((select count(*) from public.mv_votes v where v.room_id=r.id and v.question_index=r.current_index and v.choice=g.i) order by g.i),'[]'::jsonb) into counts from generate_series(0,jsonb_array_length(q->'options')-1) g(i);
 return jsonb_build_object('id',r.id,'pin',r.pin,'title',r.title,'phase',r.phase,'index',r.current_index,'length',jsonb_array_length(r.questions),'question',case when r.phase='lobby' and r.owner<>auth.uid() then null else q end,'counts',case when r.owner=auth.uid() or r.phase in ('results','ended') then counts else null end,'members',(select count(*) from public.mv_members where room_id=r.id),'answered',(select count(*) from public.mv_votes where room_id=r.id and question_index=r.current_index),'choice',(select choice from public.mv_votes where room_id=r.id and question_index=r.current_index and user_id=auth.uid()),'host',r.owner=auth.uid());
end $$;
create function public.mv_create(p_title text,p_questions jsonb) returns uuid language plpgsql security definer set search_path='' as $$ declare rid uuid; code text; q jsonb; o jsonb; begin
 if auth.uid() is null or coalesce((auth.jwt()->>'is_anonymous')::boolean,true) then raise exception 'Entre com uma conta de apresentador'; end if;
 if p_title is null or length(trim(p_title)) not between 1 and 120 or p_questions is null or jsonb_typeof(p_questions)<>'array' or jsonb_array_length(p_questions) not between 1 and 30 then raise exception 'Enquete inválida'; end if;
 for q in select value from jsonb_array_elements(p_questions) loop
 if jsonb_typeof(q->'text') is distinct from 'string' or length(trim(q->>'text')) not between 1 and 240 or jsonb_typeof(q->'options') is distinct from 'array' or jsonb_array_length(q->'options') not between 2 and 6 then raise exception 'Pergunta inválida'; end if;
 for o in select value from jsonb_array_elements(q->'options') loop if jsonb_typeof(o)<>'string' or length(trim(o#>>'{}')) not between 1 and 120 then raise exception 'Alternativa inválida'; end if; end loop; end loop;
 for attempt in 1..20 loop code:=lpad(floor(random()*1000000)::text,6,'0'); begin insert into public.mv_rooms(pin,owner,title,questions) values(code,auth.uid(),trim(p_title),p_questions) returning id into rid; exit; exception when unique_violation then null; end; end loop;
 if rid is null then raise exception 'Não foi possível gerar PIN'; end if;
 insert into public.mv_signals(room_id) values(rid); return rid; end $$;
create function public.mv_join(p_pin text) returns uuid language plpgsql security definer set search_path='' as $$ declare r public.mv_rooms; begin
 if auth.uid() is null then raise exception 'Sessão inválida'; end if;
 select * into r from public.mv_rooms where pin=p_pin for update;
 if not found or r.phase='ended' then raise exception 'PIN inválido ou sala encerrada'; end if;
 if r.owner<>auth.uid() then insert into public.mv_members values(r.id,auth.uid()) on conflict do nothing; update public.mv_signals set revision=revision+1 where room_id=r.id; end if; return r.id; end $$;
create function public.mv_vote(p_room uuid,p_index int,p_choice int) returns void language plpgsql security definer set search_path='' as $$ declare r public.mv_rooms; begin
 select * into r from public.mv_rooms where id=p_room for update;
 if not found or r.phase<>'open' or r.current_index<>p_index or p_index is null or p_choice is null or p_choice<0 or p_choice>=jsonb_array_length(r.questions->p_index->'options') then raise exception 'Votação indisponível'; end if;
 if not exists(select 1 from public.mv_members where room_id=p_room and user_id=auth.uid()) then raise exception 'Entre na sala primeiro'; end if;
 insert into public.mv_votes values(p_room,auth.uid(),p_index,p_choice);
 update public.mv_signals set revision=revision+1 where room_id=p_room; end $$;
create function public.mv_control(p_room uuid,p_action text) returns void language plpgsql security definer set search_path='' as $$ declare r public.mv_rooms; begin
 select * into r from public.mv_rooms where id=p_room and owner=auth.uid() for update;
 if not found then raise exception 'Acesso negado'; end if;
 if p_action='start' and r.phase='lobby' then update public.mv_rooms set phase='open' where id=r.id;
 elsif p_action='reveal' and r.phase='open' then update public.mv_rooms set phase='results' where id=r.id;
 elsif p_action='next' and r.phase='results' and r.current_index+1<jsonb_array_length(r.questions) then update public.mv_rooms set phase='open',current_index=current_index+1 where id=r.id;
 elsif p_action='end' and r.phase<>'ended' then update public.mv_rooms set phase='ended' where id=r.id;
 else raise exception 'Transição inválida'; end if;
 update public.mv_signals set revision=revision+1 where room_id=r.id; end $$;
create function public.mv_list() returns jsonb language sql security definer set search_path='' as $$ select coalesce(jsonb_agg(jsonb_build_object('id',id,'title',title,'pin',pin,'phase',phase,'length',jsonb_array_length(questions)) order by created_at desc),'[]'::jsonb) from public.mv_rooms where owner=auth.uid() $$;
create function public.mv_report(p_room uuid) returns jsonb language plpgsql security definer set search_path='' as $$ declare r public.mv_rooms; result jsonb; begin select * into r from public.mv_rooms where id=p_room and owner=auth.uid(); if not found then raise exception 'Acesso negado'; end if; select coalesce(jsonb_agg(jsonb_build_object('question',q.value->>'text','option',o.value#>>'{}','votes',(select count(*) from public.mv_votes v where v.room_id=r.id and v.question_index=q.ordinality-1 and v.choice=o.ordinality-1)) order by q.ordinality,o.ordinality),'[]'::jsonb) into result from jsonb_array_elements(r.questions) with ordinality q cross join lateral jsonb_array_elements(q.value->'options') with ordinality o; return result; end $$;
revoke execute on function public.mv_allowed(uuid),public.mv_state(uuid),public.mv_create(text,jsonb),public.mv_join(text),public.mv_vote(uuid,int,int),public.mv_control(uuid,text),public.mv_list(),public.mv_report(uuid) from public,anon;
grant execute on function public.mv_allowed(uuid),public.mv_state(uuid),public.mv_create(text,jsonb),public.mv_join(text),public.mv_vote(uuid,int,int),public.mv_control(uuid,text),public.mv_list(),public.mv_report(uuid) to authenticated;
commit;
