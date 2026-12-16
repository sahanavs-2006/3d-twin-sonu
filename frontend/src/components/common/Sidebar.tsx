import React from 'react';
import {
  LayoutDashboard,
  MapPin,
  Database,
  Box,
  Activity,
  AlertTriangle,
  BrainCircuit,
  FileCheck2,
  FlaskConical
} from 'lucide-react';
import { CorridorItem } from '../../types/infrastructure';

interface SidebarProps {
  currentPage: number;
  onSelectPage: (page: number) => void;
  corridors: CorridorItem[];
  selectedCorridorId: string;
  onSelectCorridor: (id: string) => void;
}

interface NavItem {
  pageNumber: number;
  title: string;
  icon: React.ComponentType<{ className?: string }>;
}

export const Sidebar: React.FC<SidebarProps> = ({
  currentPage,
  onSelectPage,
  corridors,
  selectedCorridorId,
  onSelectCorridor,
}) => {
  const navItems: NavItem[] = [
    { pageNumber: 1, title: 'Dashboard', icon: LayoutDashboard },
    { pageNumber: 2, title: '2D Route Map (BLR)', icon: MapPin },
    { pageNumber: 3, title: 'Dataset Management', icon: Database },
    { pageNumber: 4, title: '3D Digital Twin', icon: Box },
    { pageNumber: 5, title: 'Uncertainty Analysis', icon: Activity },
    { pageNumber: 6, title: 'Excavation Simulator', icon: AlertTriangle },
    { pageNumber: 7, title: 'AI Risk Prediction', icon: BrainCircuit },
    { pageNumber: 8, title: 'Decision Support', icon: FileCheck2 },
    { pageNumber: 9, title: 'Research Validation', icon: FlaskConical }
  ];

  return (
    <aside className="w-60 bg-white border-r border-slate-200 flex flex-col justify-between shrink-0 select-none">
      {/* Navigation Links */}
      <nav className="py-4 px-3 space-y-1 overflow-y-auto">
        <div className="px-3 pb-2 text-[11px] font-semibold tracking-wider text-slate-400 uppercase">
          Navigation
        </div>

        <div className="px-3 pb-3 lg:hidden">
          <label htmlFor="mobile-corridor-select" className="block text-[11px] font-semibold text-slate-500 mb-1">
            Study area
          </label>
          <select
            id="mobile-corridor-select"
            aria-label="Select Bengaluru study area"
            value={selectedCorridorId}
            onChange={(event) => onSelectCorridor(event.target.value)}
            className="w-full rounded-lg border border-slate-200 bg-white px-2 py-2 text-xs text-slate-800"
          >
            {corridors.map((corridor) => (
              <option key={corridor.id} value={corridor.id}>{corridor.name}</option>
            ))}
          </select>
        </div>

        {navItems.map((item) => {
          const Icon = item.icon;
          const isActive = currentPage === item.pageNumber;

          return (
            <button
              key={item.pageNumber}
              onClick={() => onSelectPage(item.pageNumber)}
              className={`w-full text-left px-3 py-2 rounded-lg text-sm transition-colors flex items-center gap-3 ${
                isActive
                  ? 'bg-blue-50 text-blue-700 font-semibold'
                  : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900 font-medium'
              }`}
            >
              <Icon
                className={`w-4 h-4 shrink-0 ${
                  isActive ? 'text-blue-600' : 'text-slate-400'
                }`}
              />
              <span className="truncate">{item.title}</span>
            </button>
          );
        })}
      </nav>

      {/* Footer Info */}
      <div className="p-4 border-t border-slate-200 bg-slate-50/70">
        <div className="text-xs font-semibold text-slate-700">
          RVCE Bengaluru
        </div>
        <div className="text-[11px] text-slate-500 mt-0.5">
          Subsurface Digital Twin v2.4
        </div>
      </div>
    </aside>
  );
};
