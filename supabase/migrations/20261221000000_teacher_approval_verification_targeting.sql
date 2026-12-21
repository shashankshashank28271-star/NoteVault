alter table public.user_profiles
    add column if not exists teacher_status text not null default 'not_requested',
    add column if not exists is_verified boolean not null default false,
    add column if not exists verified_by uuid references auth.users(id) on delete set null;

alter table public.user_profiles
    drop constraint if exists user_profiles_teacher_status_check;
alter table public.user_profiles
    add constraint user_profiles_teacher_status_check
    check (teacher_status in ('not_requested', 'pending', 'approved', 'rejected'));

update public.user_profiles
set role = 'student',
    teacher_status = 'pending'
where role = 'teacher'
  and teacher_status = 'not_requested';

create index if not exists user_profiles_teacher_approval_idx
    on public.user_profiles (teacher_status, created_at desc);

alter table public.announcements
    add column if not exists target_branch text,
    add column if not exists target_semester smallint,
    add column if not exists target_section text;

update public.announcements
set target_branch = coalesce(nullif(trim(branch), ''), 'all'),
    target_semester = case
        when regexp_replace(coalesce(semester::text, ''), '[^0-9]', '', 'g')
            ~ '^[1-8]$'
        then regexp_replace(coalesce(semester::text, ''), '[^0-9]', '', 'g')::smallint
        else null
    end,
    target_section = 'all'
where target_branch is null;

alter table public.announcements
    alter column target_branch set default 'all',
    alter column target_branch set not null,
    alter column target_section set default 'all',
    alter column target_section set not null;

create index if not exists ix_announcements_target_audience
    on public.announcements (
        target_branch,
        target_semester,
        target_section,
        created_at desc
    );

drop policy if exists "Teachers manage their own announcements"
    on public.announcements;
create policy "Approved teachers manage announcements"
    on public.announcements for all to authenticated
    using (
        auth.uid() = teacher_id
        and exists (
            select 1
            from public.user_profiles
            where user_id = auth.uid()
              and (
                  (role = 'teacher' and teacher_status = 'approved')
                  or role = 'admin'
              )
        )
    )
    with check (
        auth.uid() = teacher_id
        and exists (
            select 1
            from public.user_profiles
            where user_id = auth.uid()
              and (
                  (role = 'teacher' and teacher_status = 'approved')
                  or role = 'admin'
              )
        )
    );

create or replace function public.notify_announcement_recipients()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
begin
    insert into public.user_notifications (
        user_id,
        title,
        message,
        link_url
    )
    select
        profile.user_id::text,
        'New Class Announcement',
        new.message,
        '/dashboard'
    from public.user_profiles as profile
    where profile.role = 'student'
      and (
          lower(trim(coalesce(new.target_branch, 'all'))) in ('', 'all', '*')
          or (
              case lower(trim(coalesce(profile.branch, '')))
                  when 'ce' then 'cv'
                  else lower(trim(coalesce(profile.branch, '')))
              end
              =
              case lower(trim(coalesce(new.target_branch, 'all')))
                  when 'ce' then 'cv'
                  else lower(trim(coalesce(new.target_branch, 'all')))
              end
          )
      )
      and (
          new.target_semester is null
          or lower(trim(profile.semester::text)) in (
              new.target_semester::text,
              'sem ' || new.target_semester::text,
              'semester ' || new.target_semester::text
          )
      )
      and (
          lower(trim(coalesce(new.target_section, 'all'))) in ('', 'all', '*')
          or regexp_replace(
              lower(trim(coalesce(profile.section, ''))),
              '^section[[:space:]]*',
              ''
          ) = lower(trim(new.target_section))
      );
    return new;
end;
$$;

drop trigger if exists announcement_recipients_notification
    on public.announcements;
create trigger announcement_recipients_notification
    after insert on public.announcements
    for each row execute function public.notify_announcement_recipients();

grant select, insert, update, delete on public.announcements to service_role;
grant select, insert, update, delete on public.user_profiles to service_role;
grant select, insert, update, delete on public.user_notifications to service_role;

do $$
begin
    if to_regclass('public.user_notifications_id_seq') is not null then
        execute 'grant usage, select on sequence public.user_notifications_id_seq to service_role';
    end if;
end;
$$;
