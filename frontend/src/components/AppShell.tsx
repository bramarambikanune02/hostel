import React, { useState } from 'react';
import {
  Bell,
  LogOut,
  Menu,
  X,
  Siren,
  Sparkles,
  Check,
  Building2,
} from 'lucide-react';
import { AppMeta, NotificationItem, User } from '../types';
import { formatRelativeTime } from '../lib/api';

export interface NavItem {
  id: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  badge?: number;
  badgeTone?: 'rose' | 'indigo' | 'violet' | 'amber';
}

interface Props {
  user: User;
  meta: AppMeta;
  navItems: NavItem[];
  activeTab: string;
  onSelectTab: (id: string) => void;
  notifications: NotificationItem[];
  unreadCount: number;
  onMarkRead: (id: string) => void;
  onMarkAllRead: () => void;
  onLogout: () => void;
  onOpenSos?: () => void;
  pageTitle: string;
  pageSubtitle?: string;
  headerActions?: React.ReactNode;
  children: React.ReactNode;
}

export function AppShell({
  user,
  meta,
  navItems,
  activeTab,
  onSelectTab,
  notifications,
  unreadCount,
  onMarkRead,
  onMarkAllRead,
  onLogout,
  onOpenSos,
  pageTitle,
  pageSubtitle,
  headerActions,
  children,
}: Props) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);

  const roleLabels = {
    student: 'Student Portal',
    department_admin: user.department_short_name ? `${user.department_short_name} Admin` : 'Department Admin',
    warden: 'Warden Command',
  };

  const badgeColors = {
    rose: 'bg-rose-500 text-white',
    indigo: 'bg-indigo-500 text-white',
    violet: 'bg-violet-500 text-white',
    amber: 'bg-amber-500 text-slate-950',
  };

  const SidebarContent = (
    <div className="flex h-full flex-col bg-slate-950 text-slate-200">
      {/* Brand */}
      <div className="flex items-center gap-3 px-5 py-5 border-b border-slate-800/80">
        <div className="h-9 w-9 rounded-xl bg-indigo-600 flex items-center justify-center shadow-lg shadow-indigo-600/30">
          <Building2 className="w-5 h-5 text-white" />
        </div>
        <div className="min-w-0">
          <p className="text-sm font-extrabold tracking-tight text-white">HostelOS AI</p>
          <p className="text-[11px] font-medium text-indigo-300 truncate">{roleLabels[user.role]}</p>
        </div>
      </div>

      {/* Prominent Student SOS Button */}
      {user.role === 'student' && onOpenSos && (
        <div className="px-4 pt-4">
          <button
            onClick={() => {
              setMobileOpen(false);
              onOpenSos();
            }}
            className="w-full rounded-xl bg-red-600 hover:bg-red-700 py-2.5 px-3 text-xs font-extrabold text-white flex items-center justify-center gap-2 shadow-lg shadow-red-600/25 animate-pulse-ring transition"
          >
            <Siren className="w-4 h-4" />
            EMERGENCY SOS
          </button>
        </div>
      )}

      {/* Navigation */}
      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
        {navItems.map((item) => {
          const active = activeTab === item.id;
          return (
            <button
              key={item.id}
              onClick={() => {
                onSelectTab(item.id);
                setMobileOpen(false);
              }}
              className={`w-full flex items-center justify-between gap-2.5 rounded-xl px-3.5 py-2.5 text-xs font-semibold transition ${
                active
                  ? 'bg-indigo-600 text-white shadow-sm'
                  : 'text-slate-400 hover:bg-slate-900 hover:text-white'
              }`}
            >
              <span className="flex items-center gap-2.5 truncate">
                <item.icon className="w-4 h-4 shrink-0" />
                <span className="truncate">{item.label}</span>
              </span>
              {item.badge !== undefined && item.badge > 0 && (
                <span
                  className={`rounded-full px-1.5 py-0.5 text-[10px] font-bold leading-none ${
                    badgeColors[item.badgeTone || 'indigo']
                  }`}
                >
                  {item.badge}
                </span>
              )}
            </button>
          );
        })}
      </nav>

      {/* AI Engine Status */}
      <div className="mx-3 mb-3 rounded-xl bg-slate-900 border border-slate-800 p-3 space-y-1">
        <div className="flex items-center gap-1.5 text-[11px] font-bold text-indigo-300">
          <Sparkles className="w-3.5 h-3.5" />
          {meta.ai_status.mode === 'live_llm' ? 'Live LLM Engine' : 'Local Hybrid Demo AI'}
        </div>
        <p className="text-[10px] text-slate-400 leading-snug">
          {meta.ai_status.mode === 'live_llm'
            ? meta.ai_status.provider
            : 'No external LLM key set · TF-IDF + Safety Rules active.'}
        </p>
      </div>

      {/* User Profile */}
      <div className="border-t border-slate-800/80 p-4 flex items-center justify-between gap-2">
        <div className="min-w-0">
          <p className="text-xs font-bold text-white truncate">{user.full_name}</p>
          <p className="text-[11px] text-slate-400 truncate">
            {user.role === 'student'
              ? `${user.hostel_block} · Rm ${user.room_number}`
              : user.department_name || user.email}
          </p>
        </div>
        <button
          onClick={onLogout}
          title="Sign out"
          className="rounded-lg p-2 text-slate-400 hover:bg-slate-800 hover:text-white transition"
        >
          <LogOut className="w-4 h-4" />
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-slate-50">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block w-64 shrink-0 sticky top-0 h-screen">{SidebarContent}</aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-slate-950/60" onClick={() => setMobileOpen(false)} />
          <div className="relative w-64 max-w-[80vw] h-full">{SidebarContent}</div>
          <button
            onClick={() => setMobileOpen(false)}
            className="absolute top-3 right-3 rounded-full bg-white/90 p-2 text-slate-800"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-30 bg-white/90 backdrop-blur border-b border-slate-200/80 px-4 sm:px-6 lg:px-8 py-3.5 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden rounded-lg p-2 text-slate-600 hover:bg-slate-100"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="min-w-0">
              <h1 className="text-base sm:text-lg font-extrabold tracking-tight text-slate-900 truncate">
                {pageTitle}
              </h1>
              {pageSubtitle && <p className="text-xs text-slate-500 truncate hidden sm:block">{pageSubtitle}</p>}
            </div>
          </div>

          <div className="flex items-center gap-2 sm:gap-3 shrink-0">
            {headerActions}

            {/* Notifications Popover */}
            <div className="relative">
              <button
                onClick={() => setNotifOpen((v) => !v)}
                className="relative rounded-xl border border-slate-200 bg-white p-2 text-slate-600 hover:bg-slate-50 transition"
                aria-label="Notifications"
              >
                <Bell className="w-4 h-4" />
                {unreadCount > 0 && (
                  <span className="absolute -top-1 -right-1 h-4 min-w-[16px] px-1 rounded-full bg-rose-600 text-[10px] font-bold text-white flex items-center justify-center">
                    {unreadCount > 9 ? '9+' : unreadCount}
                  </span>
                )}
              </button>

              {notifOpen && (
                <>
                  <div className="fixed inset-0 z-30" onClick={() => setNotifOpen(false)} />
                  <div className="absolute right-0 mt-2 w-80 sm:w-96 z-40 rounded-2xl bg-white border border-slate-200 shadow-2xl overflow-hidden">
                    <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between bg-slate-50">
                      <span className="text-xs font-bold text-slate-800">Notifications ({unreadCount} unread)</span>
                      {unreadCount > 0 && (
                        <button
                          onClick={onMarkAllRead}
                          className="text-[11px] font-semibold text-indigo-600 hover:text-indigo-800 inline-flex items-center gap-1"
                        >
                          <Check className="w-3 h-3" /> Mark all read
                        </button>
                      )}
                    </div>
                    <div className="max-h-80 overflow-y-auto divide-y divide-slate-100">
                      {notifications.length === 0 ? (
                        <p className="p-6 text-center text-xs text-slate-400">No notifications yet.</p>
                      ) : (
                        notifications.slice(0, 15).map((n) => (
                          <button
                            key={n.id}
                            onClick={() => onMarkRead(n.id)}
                            className={`w-full text-left px-4 py-3 hover:bg-slate-50 transition ${
                              n.is_read ? 'opacity-70' : 'bg-indigo-50/30'
                            }`}
                          >
                            <div className="flex items-start justify-between gap-2">
                              <p className="text-xs font-bold text-slate-900">{n.title}</p>
                              <span className="text-[10px] text-slate-400 shrink-0">
                                {formatRelativeTime(n.created_at)}
                              </span>
                            </div>
                            <p className="text-[11px] text-slate-600 mt-0.5 leading-snug">{n.message}</p>
                          </button>
                        ))
                      )}
                    </div>
                    <div className="px-4 py-2 bg-slate-50 border-t border-slate-100 text-[10px] text-slate-500">
                      Active: In-App · Email/SMS/WhatsApp: Not Configured
                    </div>
                  </div>
                </>
              )}
            </div>
          </div>
        </header>

        <main className="flex-1 px-4 sm:px-6 lg:px-8 py-6 max-w-[1440px] w-full mx-auto">
          {children}
        </main>
      </div>
    </div>
  );
}
