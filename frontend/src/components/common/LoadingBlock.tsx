import React from 'react';
import { Loader2 } from 'lucide-react';

interface LoadingBlockProps {
  message?: string;
}

export const LoadingBlock: React.FC<LoadingBlockProps> = ({
  message = 'Computing backend analytics...',
}) => (
  <div className="bg-white border border-slate-200 rounded-2xl p-10 flex flex-col items-center justify-center gap-3 text-slate-600 shadow-sm">
    <Loader2 className="w-7 h-7 text-blue-600 animate-spin" />
    <span className="text-xs font-semibold text-slate-600">{message}</span>
  </div>
);
