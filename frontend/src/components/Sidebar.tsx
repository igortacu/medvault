import * as Dialog from '@radix-ui/react-dialog';
import { useState } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import {
  Activity,
  ChevronRight,
  Menu,
  Pill,
  ScanLine,
  FileCheck2,
  FlaskConical,
  Hospital,
  LogOut,
  ShieldCheck,
  Users,
  X,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Avatar } from './Avatar';
import { LanguageSwitcher } from './LanguageSwitcher';
import { IconButton } from './IconButton';
import { CaregiverRequestsMenu } from './CaregiverRequestsMenu';
import { useDatasetStore } from '../store/datasetStore.ts';
import { canViewTab, type RecordTab } from '../lib/recipientAccess.ts';

type SidebarLink = {
  to: string;
  label:
    | 'diagnostics'
    | 'prescriptions'
    | 'certificates'
    | 'otherMedicalInfo'
    | 'institutions'
    | 'recipients'
    | 'scan';
  icon: typeof Activity;
  /** Shown in a recipient's vault only when they've shared this tab. */
  tab?: RecordTab;
  /** Manages the user's own account, so hidden in a recipient's vault. */
  ownOnly?: boolean;
};

const links: SidebarLink[] = [
  {
    to: '/documents',
    label: 'diagnostics',
    icon: Activity,
    tab: 'diagnostics',
  },
  {
    to: '/documents/prescriptions',
    label: 'prescriptions',
    icon: Pill,
    tab: 'prescriptions',
  },
  {
    to: '/documents/certificates',
    label: 'certificates',
    icon: FileCheck2,
    tab: 'certificates',
  },
  {
    to: '/documents/other_medications',
    label: 'otherMedicalInfo',
    icon: FlaskConical,
    tab: 'otherMedicalInfo',
  },
  {
    to: '/scan',
    label: 'scan',
    icon: ScanLine,
    ownOnly: true,
  },
  {
    to: '/institutions',
    label: 'institutions',
    icon: Hospital,
    ownOnly: true,
  },

  { to: '/recipients', label: 'recipients', icon: Users },
];

function Sidebar() {
  const { t } = useTranslation('nav');
  const [openLocationKey, setOpenLocationKey] = useState<string | null>(null);
  const location = useLocation();
  const open = openLocationKey === location.key;

  const currentUser = useDatasetStore((state) => state.currentUser);
  const patientProfile = useDatasetStore((state) => state.patientProfile);
  const activeRecipient = useDatasetStore((state) => state.activeRecipient);
  const logout = useDatasetStore((state) => state.logout);

  // Not gated on isLoading: switching vaults reloads records, and the
  // sidebar shouldn't disappear while that happens.
  if (!currentUser) return null;
  const visibleLinks = links.filter(({ tab, ownOnly }) =>
    tab ? canViewTab(activeRecipient, tab) : !(ownOnly && activeRecipient)
  );
  // /profile shows whoever's vault is open, so the footer link does too.
  const fullName =
    activeRecipient?.name ??
    (patientProfile
      ? `${patientProfile.first_name} ${patientProfile.last_name}`
      : currentUser.phone);
  return (
    <Dialog.Root
      open={open}
      onOpenChange={(nextOpen) =>
        setOpenLocationKey(nextOpen ? location.key : null)
      }
    >
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col bg-primary-600 text-white lg:flex">
        <div className="border-b border-white/10 px-6 py-6">
          <Link
            to="/documents"
            className="font-display text-lg font-semibold tracking-tight focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white focus-visible:ring-offset-2 focus-visible:ring-offset-primary-600"
          >
            Medvault
          </Link>
          {activeRecipient && (
            <p className="mt-2 truncate text-xs font-medium uppercase tracking-wide text-primary-100">
              {t('caregiverView', { name: activeRecipient.name })}
            </p>
          )}
          <LanguageSwitcher tone="dark" className="mt-4" />
        </div>

        <nav
          aria-label={t('mainNavigation')}
          className="flex flex-col gap-1 p-4"
        >
          {visibleLinks.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/documents'}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-card px-4 py-2.5 text-sm font-medium font-sans transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white ${
                  isActive
                    ? 'bg-white text-primary-600 shadow-card'
                    : 'text-primary-50 hover:bg-primary-500/60 hover:text-white'
                }`
              }
            >
              <Icon size={18} strokeWidth={2} />
              {t(label)}
            </NavLink>
          ))}
        </nav>

        <div className="mt-auto border-t border-white/10">
          {!activeRecipient && (
            <NavLink
              to="/caregiver"
              className={({ isActive }) =>
                `flex items-center gap-3 px-6 py-3 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white ${
                  isActive
                    ? 'bg-primary-700/60 text-white'
                    : 'text-primary-50 hover:bg-primary-500/60 hover:text-white'
                }`
              }
            >
              <ShieldCheck size={18} strokeWidth={2} />
              {t('caregiver')}
            </NavLink>
          )}
          <div className="flex items-center gap-1 pr-3">
            <NavLink
              to="/profile"
              className={({ isActive }) =>
                `flex min-w-0 flex-1 items-center gap-3 px-6 py-5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white ${
                  isActive
                    ? 'bg-primary-700/60 text-white'
                    : 'text-primary-50 hover:bg-primary-500/60 hover:text-white'
                }`
              }
            >
              <Avatar name={fullName} size="sm" />
              <span className="truncate">{fullName}</span>
            </NavLink>
            <CaregiverRequestsMenu
              panelSide="above"
              buttonClassName="text-white hover:bg-white/10"
            />
            <IconButton
              icon={<LogOut size={18} strokeWidth={2} />}
              aria-label={t('signOut')}
              title={t('signOut')}
              onClick={logout}
              className="text-white hover:bg-white/10 focus-visible:ring-white"
            />
          </div>
        </div>
      </aside>

      <header className="sticky top-0 z-30 border-b border-primary-100/80 bg-white/95 text-ink-900 shadow-sm backdrop-blur lg:hidden">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6 lg:px-10">
          <div className="flex min-w-0 items-center gap-3">
            <Dialog.Trigger asChild>
              <IconButton
                icon={<Menu size={21} strokeWidth={2.25} />}
                aria-label={t('openMenu')}
                className="text-primary-600 hover:bg-primary-50 focus-visible:ring-primary-500"
              />
            </Dialog.Trigger>

            <Link
              to="/documents"
              className="font-display text-lg font-semibold tracking-tight text-primary-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 focus-visible:ring-offset-2"
            >
              Medvault
            </Link>
          </div>

          <div className="flex min-w-0 items-center gap-1">
            <NavLink
              to="/profile"
              className={({ isActive }) =>
                `flex min-w-0 items-center gap-2 rounded-pill p-1 pr-2 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 focus-visible:ring-offset-2 ${
                  isActive ? 'bg-primary-50' : 'hover:bg-primary-50'
                }`
              }
            >
              <Avatar name={fullName} size="sm" />
              <span className="hidden truncate text-sm font-medium text-ink-900 sm:block">
                {fullName}
              </span>
              <span className="sr-only">{t('openProfile')}</span>
            </NavLink>
            <CaregiverRequestsMenu
              panelSide="below"
              buttonClassName="text-ink-600 hover:bg-primary-50"
            />
            {!activeRecipient && (
              <NavLink
                to="/caregiver"
                className={({ isActive }) =>
                  `flex items-center rounded-pill p-2 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 focus-visible:ring-offset-2 ${
                    isActive
                      ? 'bg-primary-50 text-primary-600'
                      : 'text-ink-600 hover:bg-primary-50'
                  }`
                }
                aria-label={t('openCaregiver')}
              >
                <ShieldCheck size={20} strokeWidth={2} />
              </NavLink>
            )}
          </div>
        </div>
      </header>

      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-primary-900/40 backdrop-blur-[2px]" />
        <Dialog.Content className="fixed inset-y-0 left-0 z-50 flex w-[min(20rem,calc(100vw-1.5rem))] flex-col bg-primary-600 text-white shadow-2xl focus:outline-none">
          <div className="flex items-center justify-between border-b border-white/10 px-5 py-5">
            <Dialog.Title className="font-display text-lg font-semibold tracking-tight">
              Medvault
            </Dialog.Title>
            <Dialog.Close asChild>
              <IconButton
                icon={<X size={20} strokeWidth={2.25} />}
                aria-label={t('closeMenu')}
                className="text-white hover:bg-white/10 focus-visible:ring-white"
              />
            </Dialog.Close>
          </div>

          <Dialog.Description className="px-5 pb-2 pt-5 text-sm text-primary-100">
            {activeRecipient
              ? t('viewingShared', { name: activeRecipient.name })
              : t('menuDescription')}
          </Dialog.Description>
          <LanguageSwitcher tone="dark" className="mx-5 mt-3 self-start" />

          <nav
            aria-label={t('mainNavigation')}
            className="flex flex-col gap-1 p-4"
          >
            {visibleLinks.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                end={to === '/documents'}
                onClick={() => setOpenLocationKey(null)}
                className={({ isActive }) =>
                  `flex items-center justify-between gap-3 rounded-card px-4 py-3 text-sm font-medium font-sans transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white ${
                    isActive
                      ? 'bg-white text-primary-600 shadow-card'
                      : 'text-primary-50 hover:bg-primary-500/60 hover:text-white'
                  }`
                }
              >
                <span className="flex items-center gap-3">
                  <Icon size={18} strokeWidth={2} />
                  {t(label)}
                </span>
                <ChevronRight size={16} aria-hidden="true" />
              </NavLink>
            ))}
          </nav>

          <div className="mt-auto border-t border-white/10 p-4">
            <button
              type="button"
              onClick={logout}
              className="flex w-full items-center gap-3 rounded-card px-4 py-3 text-sm font-medium text-primary-50 transition-colors hover:bg-primary-500/60 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white"
            >
              <LogOut size={18} strokeWidth={2} />
              {t('signOut')}
            </button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export default Sidebar;
