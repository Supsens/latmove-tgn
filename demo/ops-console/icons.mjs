const paths = {
  refresh:'<path d="M4 10a8 8 0 0 1 14-4l2 2m0-5v5h-5M20 14a8 8 0 0 1-14 4l-2-2m0 5v-5h5"/>',
  overview:'<rect x="3" y="3" width="7" height="7" rx="1.3"/><rect x="14" y="3" width="7" height="7" rx="1.3"/><rect x="3" y="14" width="7" height="7" rx="1.3"/><rect x="14" y="14" width="7" height="7" rx="1.3"/>',
  inbox:'<path d="m3 14 3.5-9h11L21 14v5.2a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1Z"/><path d="M3 14h5.5L10 17h4l1.5-3H21"/>',
  assets:'<rect x="3" y="3" width="18" height="7" rx="1.5"/><rect x="3" y="14" width="18" height="7" rx="1.5"/><path d="M7 6.5h.01M7 17.5h.01m6-11H17m-4 11H17"/>',
  activity:'<path d="M3 12h4l3-8 4 16 3-8h4"/>',
  alert:'<path d="M10.4 4.8 2.9 18a1.5 1.5 0 0 0 1.3 2.2h15.6a1.5 1.5 0 0 0 1.3-2.2L13.6 4.8a1.85 1.85 0 0 0-3.2 0Z"/><path d="M12 9v4m0 3.4v.1"/>',
  clock:'<circle cx="12" cy="12" r="8.7"/><path d="M12 7v5l3.3 2"/>',
  network:'<rect x="9" y="3" width="6" height="5.5" rx="1"/><rect x="2" y="16" width="6" height="5" rx="1"/><rect x="16" y="16" width="6" height="5" rx="1"/><path d="M12 8.5V12H5v4m7-4h7v4"/>',
  monitor:'<rect x="3" y="4.3" width="18" height="12.8" rx="2"/><path d="M9 21h6m-3-4v4"/>',
  database:'<ellipse cx="12" cy="5.5" rx="8" ry="3"/><path d="M4 5.5v6c0 4 16 4 16 0v-6M4 11v6.5c0 4 16 4 16 0V11"/>',
  plus:'<path d="M12 5v14M5 12h14"/>',
  chevron:'<path d="m9 5 7 7-7 7"/>',down:'<path d="m6 9 6 6 6-6"/>',
  arrow:'<path d="M4 12h15m-6-6 6 6-6 6"/>',back:'<path d="M20 12H5m6-6-6 6 6 6"/>',
  filter:'<path d="M3 7h7m4 0h7M3 17h2m4 0h12"/><circle cx="12" cy="7" r="2"/><circle cx="7" cy="17" r="2"/>',
  export:'<path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4"/>',
  edit:'<path d="m14.5 5.5 4 4M4 20l4.6-1.1L20 7.5a2.85 2.85 0 0 0-4-4L4.8 14.9 4 20Z"/>',
  search:'<circle cx="10.5" cy="10.5" r="6.8"/><path d="m16 16 5 5"/>',
  close:'<path d="m6 6 12 12M18 6 6 18"/>',check:'<path d="m4 12 5 5L20 6"/>',
  layers:'<path d="m12 3 10 5-10 5L2 8l10-5Zm-9 9 9 4.5 9-4.5M3 16l9 4.5 9-4.5"/>',
  document:'<path d="M6 3h8l4 4v14H6zM14 3v5h4M9 12h6m-6 4h6"/>',
  shield:'<path d="M12 2.5 20 6v5c0 4.9-3.5 8.7-8 10.5-4.5-1.8-8-5.6-8-10.5V6Z"/><path d="m8.5 11.5 2.5 2.5 4.5-5"/>',
  expand:'<path d="M8 3H3v5m13-5h5v5M3 16v5h5m13-5v5h-5"/>',
};
export function icon(name,size=18) {
  return `<svg class="icon" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${paths[name]||''}</svg>`;
}
export const brandMark = `<svg aria-hidden="true" class="brand-mark" viewBox="0 0 36 36" fill="none"><rect width="36" height="36" rx="9" fill="#006C64"/><path d="M8 23.5l6-6 4.4 3.3L28 10.2" stroke="#fff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/><path d="M22 10.2h6v6" stroke="#fff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/><circle cx="9" cy="10.5" r="2.1" fill="#91DBBC"/></svg>`;
