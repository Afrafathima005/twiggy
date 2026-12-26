import { createPortal } from 'react-dom';
import { useEffect, useMemo, useState } from 'react';
import { ArrowRight, Bot, Check, ChefHat, Clock3, Leaf, MapPin, MessageCircle, Minus, Plus, Search, Send, ShieldCheck, ShoppingBag, Sparkles, Trash2, UserRound, X } from 'lucide-react';

type Dish = { id: string; name: string; restaurant_id: string; restaurant: string; city: string; cuisine: string; price: string; veg_type?: string; jain_friendly?: boolean; spice_level?: number; allergens?: string[] | null; allergens_known?: boolean; rating?: number; eta?: { minutes: number; label: string } };
type Restaurant = { id: string; name: string; city: string; cuisine: string; rating?: number; is_open: boolean };
type Cart = { id: string; items: { dish_id: string; name: string; quantity: number; unit_price: string; line_total: string; allergens?: string[] | null; allergens_known?: boolean }[]; subtotal: string; total: string; budget: string; within_budget: boolean; restaurant?: string; eta?: { minutes: number; label: string } };
type Message = { role: 'user' | 'assistant'; text: string; confirmation_id?: string | null; tools?: { tool: string; status: string }[] };
const API = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

export default function App() {
  const [token, setToken] = useState(localStorage.getItem('twiggy-token') || '');
  const [profile, setProfile] = useState<any>(null);
  const [restaurants, setRestaurants] = useState<Restaurant[]>([]);
  const [dishes, setDishes] = useState<Dish[]>([]);
  const [cart, setCart] = useState<Cart | null>(null);
  const [orders, setOrders] = useState<any[]>([]);
  const [query, setQuery] = useState('');
  const [cuisine, setCuisine] = useState('All cuisines');
  const [authMode, setAuthMode] = useState<'login' | 'signup'>('signup');
  const [auth, setAuth] = useState({ email: '', password: '', display_name: '' });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [messages, setMessages] = useState<Message[]>([{ role: 'assistant', text: 'Hi! Tell me what you’re craving. I’ll respect your profile and show a preview before any order is placed.' }]);
  const [chatInput, setChatInput] = useState('');
  const [preview, setPreview] = useState<any>(null);
  const [profileOpen, setProfileOpen] = useState(false);
  const [activeTab, setActiveTab] = useState<'discover' | 'orders'>('discover');

  async function request(path: string, init: RequestInit = {}) {
    const headers = new Headers(init.headers);
    headers.set('Content-Type', 'application/json');
    if (token) headers.set('Authorization', `Bearer ${token}`);
    const response = await fetch(`${API}${path}`, { ...init, headers });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail?.message || data.detail?.code || 'Something went wrong');
    return data;
  }
  async function refresh() {
    if (!token) return;
    try {
      const [p, c, o] = await Promise.all([request('/api/profile'), request('/api/cart'), request('/api/orders')]);
      setProfile(p); setCart(c); setOrders(o);
    } catch (e: any) { setError(e.message); }
  }
  async function loadDishes() {
    if (!token) return;
    const params = new URLSearchParams();
    if (query) { params.set('text', query); params.set('restaurant_name', query); }
    const data = await request(`/api/dishes?${params}`);
    setDishes(data);
  }
  useEffect(() => { if (profile?.city) request(`/api/restaurants?city=${encodeURIComponent(profile.city)}&open_only=true`).then(setRestaurants).catch(() => undefined); }, [profile?.city]);
  useEffect(() => { if (token) { refresh(); loadDishes().catch(() => undefined); } }, [token]);
  useEffect(() => { if (token) loadDishes().catch((e) => setError(e.message)); }, [query]);
  const filteredRestaurants = useMemo(() => restaurants.filter(r => (cuisine === 'All cuisines' || r.cuisine === cuisine) && (!query || r.name.toLowerCase().includes(query.toLowerCase()) || r.cuisine.toLowerCase().includes(query.toLowerCase()))), [restaurants, cuisine, query]);
  const filteredDishes = useMemo(() => dishes.filter(d => cuisine === 'All cuisines' || d.cuisine === cuisine), [dishes, cuisine]);

  async function submitAuth(e: React.FormEvent) {
    e.preventDefault(); setLoading(true); setError('');
    try {
      const data = await request(`/api/auth/${authMode}`, { method: 'POST', body: JSON.stringify(authMode === 'signup' ? auth : { email: auth.email, password: auth.password }) });
      localStorage.setItem('twiggy-token', data.token); setToken(data.token); setProfile(data.user); setMessages([{ role: 'assistant', text: `Welcome${data.user?.display_name ? `, ${data.user.display_name}` : ''}! Set your dietary preferences and tell me what sounds good.` }]);
    } catch (e: any) { setError(e.message); } finally { setLoading(false); }
  }
  async function saveProfile(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault(); const form = new FormData(e.currentTarget);
    try { const p = await request('/api/profile', { method: 'PATCH', body: JSON.stringify({ diet: form.get('diet'), city: form.get('city'), address: form.get('address') || null, budget: Number(form.get('budget')), allergens: String(form.get('allergens') || '').split(',').map(x => x.trim()).filter(Boolean) }) }); setProfile(p); await refresh(); setProfileOpen(false); setError(''); }
    catch (e: any) { setError(e.message); }
  }
  async function addDish(dish: Dish) { setChatOpen(false);
    try { const c = await request('/api/cart/items', { method: 'POST', body: JSON.stringify({ dish_id: dish.id, quantity: 1 }) }); setCart(c); setError(''); }
    catch (e: any) {
      // A cart holds one restaurant: offer to replace it.
      if (!e.message.includes('Clear the cart') || !window.confirm('Your cart has food from another restaurant. Clear it and add this dish?')) { setError(e.message); return; }
      try { for (const item of cart?.items || []) await request(`/api/cart/items/${item.dish_id}`, { method: 'DELETE' }); setPreview(null); const c = await request('/api/cart/items', { method: 'POST', body: JSON.stringify({ dish_id: dish.id, quantity: 1 }) }); setCart(c); setError(''); }
      catch (err: any) { setError(err.message); await refresh(); }
    }
  }
  async function setQuantity(id: string, quantity: number) {
    try { if (quantity <= 0) await request(`/api/cart/items/${id}`, { method: 'DELETE' }); else await request(`/api/cart/items/${id}`, { method: 'PATCH', body: JSON.stringify({ quantity }) }); await refresh(); setPreview(null); }
    catch (e: any) { setError(e.message); }
  }
  async function prepare() {
    try { const p = await request('/api/cart/preview', { method: 'POST', body: '{}' }); setPreview(p); setError(''); }
    catch (e: any) { setError(e.message); }
  }
  async function confirmOrder() {
    if (!preview?.confirmation_id) return;
    try {
      await request('/api/orders/consent', { method: 'POST', body: JSON.stringify({ confirmation_id: preview.confirmation_id }) });
      const result = await request('/api/orders', { method: 'POST', body: JSON.stringify({ confirmation_id: preview.confirmation_id }) }); setPreview(null); await refresh(); setActiveTab('orders'); setMessages(m => [...m, { role: 'assistant', text: `Order placed! Your simulated order ID is ${result.order_id}. You can track it in Orders.` }]); }
    catch (e: any) { setError(e.message); setPreview(null); }
  }
  const [busy, setBusy] = useState(false);
  const [step, setStep] = useState('');
  const [chatOpen, setChatOpen] = useState(() => window.innerWidth > 720);
  const [listening, setListening] = useState(false);
  const [voiceNote, setVoiceNote] = useState('');
  function listen() {
    const Recognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!Recognition) { setVoiceNote('Voice input needs Chrome or Edge.'); return; }
    stopVoice();
    const rec = new Recognition(); rec.lang = 'en-IN'; rec.interimResults = true;
    rec.onstart = () => { setListening(true); setVoiceNote('Listening… speak now'); };
    rec.onresult = (e: any) => { setChatInput(Array.from(e.results as any[]).map((r: any) => r[0].transcript).join('')); setVoiceNote('Check the text, then press send'); };
    rec.onerror = (e: any) => setVoiceNote(e.error === 'not-allowed' ? 'Allow the microphone from the address bar.' : `Voice error: ${e.error}`);
    rec.onend = () => setListening(false);
    rec.start();
  }
  const [speaking, setSpeaking] = useState<number | null>(null);
  function stopVoice() { window.speechSynthesis?.cancel(); setSpeaking(null); }
  function toggleVoice(i: number, text: string) {
    const same = speaking === i; stopVoice(); if (same) return;
    const voice = new SpeechSynthesisUtterance(text);
    voice.lang = /[\u0B80-\u0BFF]/.test(text) ? 'ta-IN' : /[\u0900-\u097F]/.test(text) ? 'hi-IN' : 'en-IN';
    voice.onend = voice.onerror = () => setSpeaking(cur => cur === i ? null : cur);
    setSpeaking(i); window.speechSynthesis?.speak(voice);
  }
  function clearChat() { stopVoice(); setMessages(m => m.slice(0, 1)); setVoiceNote(''); }
  useEffect(() => {
    if (activeTab !== 'orders' || !token) return;
    const timer = setInterval(async () => {
      try { for (const o of orders) if (!['DELIVERED', 'CANCELLED'].includes(o.status)) await request(`/api/orders/${o.order_id}`); await refresh(); }
      catch { /* try again on the next tick */ }
    }, 10000);
    return () => clearInterval(timer);
  }, [activeTab, token, orders]);
  async function sendChat(text = chatInput) {
    if (busy) return;
    const value = text.trim(); if (!value) return;
    const next = [...messages, { role: 'user' as const, text: value }]; setMessages(next); setChatInput(''); setBusy(true);
    try {
      const response = await fetch(`${API}/api/chat/stream`, { method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` }, body: JSON.stringify({ message: value, history: messages.map(m => ({ role: m.role, content: m.text, confirmation_id: m.confirmation_id })) }) });
      if (!response.ok) { const detail = await response.json(); throw new Error(detail.detail?.message || 'Genie is unavailable'); }
      const reader = response.body!.getReader(); const decoder = new TextDecoder();
      let buffer = ''; let data: any = { message: 'I could not process that. Please try again.' };
      for (;;) {
        const { done, value: chunk } = await reader.read(); if (done) break;
        buffer += decoder.decode(chunk, { stream: true });
        const lines = buffer.split('\n'); buffer = lines.pop() || '';
        for (const line of lines.filter(l => l.startsWith('data: {'))) {
          const event = JSON.parse(line.slice(6));
          if (event.progress) setStep(event.progress); else data = event;
        }
      }
      setMessages(m => [...m, { role: 'assistant', text: data.message, confirmation_id: data.confirmation_id, tools: data.tool_trace }]);
      
      await refresh();
    } catch (e: any) { setError(e.message); setMessages(m => [...m, { role: 'assistant', text: 'I couldn’t reach the service just now. Your cart and profile remain unchanged.' }]); }
    finally { setBusy(false); setStep(''); }
  }
  async function trackOrder(orderId: string) {
    try { const info = await request(`/api/orders/${orderId}`); setOrders((o: any[]) => o.map(x => x.order_id === orderId ? { ...x, ...info } : x)); }
    catch (e: any) { setError(e.message); }
  }

  if (!token) return <main className="auth-page"><section className="auth-art"><div className="brand"><span className="brand-icon"><ChefHat size={22}/></span> twiggy <b>genie</b></div><div className="art-copy"><span className="eyebrow"><Sparkles size={15}/> YOUR THOUGHTFUL FOOD COMPANION</span><h1>Good food.<br/><em>Good for you.</em></h1><p>Cravings, meet care. Discover meals that fit your taste, your budget, and your way of eating.</p><div className="food-orbit"><div className="food-plate">🥗</div><span className="orbit-chip chip-a">🌶️ A little spicy</span><span className="orbit-chip chip-b">🌱 Veg friendly</span><span className="orbit-chip chip-c">♡ Allergy aware</span></div></div><div className="auth-foot">Thoughtful choices, one delicious meal at a time.</div></section><section className="auth-form-wrap"><form className="auth-card" onSubmit={submitAuth}><div className="mobile-brand brand"><span className="brand-icon"><ChefHat size={22}/></span> twiggy <b>genie</b></div><span className="eyebrow">WELCOME TO YOUR TABLE</span><h2>{authMode === 'signup' ? 'Let’s get you started' : 'Welcome back'}</h2><p className="muted">{authMode === 'signup' ? 'Create your account to make every meal feel right.' : 'Sign in to continue your food journey.'}</p>{authMode === 'signup' && <label>Your name<input value={auth.display_name} onChange={e => setAuth({ ...auth, display_name: e.target.value })} placeholder="Aarav Sharma" required/></label>}<label>Email address<input type="email" value={auth.email} onChange={e => setAuth({ ...auth, email: e.target.value })} placeholder="you@example.com" required/></label><label>Password<input type="password" value={auth.password} onChange={e => setAuth({ ...auth, password: e.target.value })} placeholder="At least 8 characters" required minLength={8}/></label>{error && <div className="error-box">{error}</div>}<button className="primary wide" disabled={loading}>{loading ? 'One moment…' : authMode === 'signup' ? 'Create my account' : 'Sign in'} <ArrowRight size={17}/></button><div className="auth-switch">{authMode === 'signup' ? 'Already have an account?' : 'New to Twiggy Genie?'} <button type="button" onClick={() => setAuthMode(authMode === 'signup' ? 'login' : 'signup')}>{authMode === 'signup' ? 'Sign in' : 'Create an account'}</button></div><small className="secure-note"><ShieldCheck size={14}/> Your food preferences stay private and in your control.</small></form></section></main>;

  return <div className="app-shell"><aside className="sidebar"><div className="brand"><span className="brand-icon"><ChefHat size={22}/></span> twiggy <b>genie</b></div><div className="side-label">YOUR SPACE</div><button className={`nav-item ${activeTab === 'discover' ? 'selected' : ''}`} onClick={() => setActiveTab('discover')}><Search size={18}/> Discover <span className="nav-dot"/></button><button className={`nav-item ${activeTab === 'orders' ? 'selected' : ''}`} onClick={() => setActiveTab('orders')}><ShoppingBag size={18}/> My orders</button><div className="sidebar-spacer"/><div className="profile-mini" onClick={() => setProfileOpen(true)}><div className="avatar">{profile?.display_name?.[0] || 'T'}</div><div className="mini-text"><b>{profile?.display_name || 'Your profile'}</b><span>{profile?.diet || 'Set preferences'}</span></div><button aria-label="Edit profile"><UserRound size={16}/></button></div><button className="signout" onClick={() => { localStorage.removeItem('twiggy-token'); setToken(''); setProfile(null); }}>Sign out</button></aside>
    <main className="main-content"><header className="topbar"><div><div className="location-label">DELIVERING TO <MapPin size={13}/></div><button className="location-btn" onClick={() => setProfileOpen(true)}>{profile?.city || 'Set your city'} <span>⌄</span></button></div><button className="mobile-profile" onClick={() => setProfileOpen(true)}><UserRound/></button><div className="top-actions"><span className="budget-pill"><span className="budget-dot"/> Budget ₹{Number(profile?.budget || 0).toLocaleString('en-IN')}</span><button className="avatar top-avatar" onClick={() => setProfileOpen(true)}>{profile?.display_name?.[0] || 'T'}</button></div></header>
      {error && <div className="toast-error"><span>{error}</span><button onClick={() => setError('')}><X size={16}/></button></div>}
      {activeTab === 'discover' ? <><section className="hero"><div className="hero-text"><span className="eyebrow"><Sparkles size={14}/> FOOD THAT FITS YOU</span><h1>What sounds<br/><em>good today?</em></h1><p>Discover delicious choices, thoughtfully matched to you.</p><div className="search-bar"><Search size={19}/><input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search dishes or restaurants…"/><kbd>↵</kbd></div></div><div className="hero-bowl"><div className="bowl-shadow"/><div className="bowl-emoji">🍛</div><div className="hero-sticker"><Leaf size={14}/> MADE FOR YOUR MOOD</div><div className="hero-sprinkle sprinkle-one">✦</div><div className="hero-sprinkle sprinkle-two">✳</div></div></section>
      <section className="content-section"><div className="section-heading"><div><span className="eyebrow">A LITTLE INSPIRATION</span><h2>Find your kind of delicious</h2></div><div className="cuisine-select"><select value={cuisine} onChange={e => setCuisine(e.target.value)}><option>All cuisines</option>{[...new Set(restaurants.map(r => r.cuisine))].sort().map(c => <option key={c}>{c}</option>)}</select></div></div><div className="quick-filters">{['All cuisines', 'South Indian', 'North Indian', 'Chinese', 'Biryani', 'Healthy'].map(c => <button key={c} className={cuisine === c ? 'filter active' : 'filter'} onClick={() => setCuisine(c)}>{c}</button>)}</div><div className="section-subtitle"><h3>Popular near you</h3><span>{filteredRestaurants.length} open restaurants</span></div><div className="restaurant-grid">{filteredRestaurants.slice(0, 6).map((r, i) => <article className="restaurant-card" key={r.id}><div className={`restaurant-art art-${i % 6}`}><span>{['🥘','🍲','🥗','🍜','🫓','🍛'][i % 6]}</span><small>{r.cuisine}</small><span className="rating">★ {r.rating ?? '—'}</span></div><div className="restaurant-info"><h3>{r.name}</h3><p><MapPin size={13}/> {r.city} <i>·</i> Open now</p><button onClick={() => { setQuery(r.name); setCuisine('All cuisines'); document.querySelector('.search-bar')?.scrollIntoView({ behavior: 'smooth' }); }}>Explore menu <ArrowRight size={14}/></button></div></article>)}</div><div className="section-subtitle dish-title"><div><span className="eyebrow">PICKED FOR YOU</span><h3>Deliciously considered</h3></div><span>{filteredDishes.length} dishes match your profile</span></div>{filteredDishes.length ? <div className="dish-grid">{filteredDishes.slice(0, 12).map(d => <article className="dish-card" key={d.id}><div className="dish-emoji">{d.name.toLowerCase().includes('dosa') ? '🥞' : d.name.toLowerCase().includes('chicken') ? '🍗' : d.name.toLowerCase().includes('rice') ? '🍚' : '🍽️'}</div><div className="dish-info"><div className="dish-tags"><span className={d.veg_type === 'veg' ? 'veg-tag' : 'nonveg-tag'}>{d.veg_type === 'veg' ? '● Veg' : `● ${d.veg_type || 'Diet info n/a'}`}</span><span>★ {d.rating ?? '—'}</span></div><h4>{d.name}</h4><p>{d.restaurant} · {d.cuisine}</p><small>{d.allergens_known ? (d.allergens?.length ? `Allergens: ${d.allergens.join(', ')}` : 'No allergens listed') : 'Allergen information unavailable'}</small><div className="dish-bottom"><b>₹{Number(d.price).toLocaleString('en-IN')}</b><span><Clock3 size={13}/> ~{d.eta?.minutes ?? '—'} min*</span><button aria-label={`Add ${d.name}`} onClick={() => addDish(d)}><Plus size={17}/></button></div></div></article>)}</div> : <div className="empty-state"><span>🥣</span><b>No dishes found just yet</b><p>Try another search or broaden your filters.</p></div>}</section></> : <section className="orders-page"><span className="eyebrow">YOUR MEALS, IN MOTION</span><h1>Your orders</h1><p className="muted">All orders are clearly marked simulations for this challenge.</p>{orders.length ? orders.map((o, i) => <article className="order-card" key={o.order_id}><div className="order-icon">🥡</div><div className="order-main"><b>Order #{o.order_id.slice(0, 8)}</b><span>₹{Number(o.total).toFixed(2)} · simulated</span><div className="timeline">{['PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED'].map((s, index) => <span className={index <= ['PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED'].indexOf(o.status) ? 'done' : ''} key={s}><i/>{s.replaceAll('_',' ')}</span>)}</div></div><button className="secondary" onClick={() => trackOrder(o.order_id)}><Clock3 size={15}/> Track</button></article>) : <div className="empty-state"><span>🛵</span><b>Your next favorite meal is out there</b><p>Once you place an order, its journey will show up here.</p><button className="primary" onClick={() => setActiveTab('discover')}>Explore food</button></div>}</section>}
    </main>
    <aside className="right-rail"><div className="rail-heading"><div><span className="eyebrow">YOUR ORDER</span><h2>Cart <span>{cart?.items?.reduce((n, x) => n + x.quantity, 0) || 0}</span></h2></div><ShoppingBag size={20}/></div>{cart?.restaurant && <div className="cart-restaurant"><span>ORDERING FROM</span><b>{cart.restaurant}</b></div>}{cart?.items?.length ? <><div className="cart-items">{cart.items.map(item => <div className="cart-line" key={item.dish_id}><div className="cart-line-top"><div><b>{item.name}</b><span>₹{Number(item.unit_price).toFixed(2)} each</span></div><button className="remove-btn" aria-label="Remove item" onClick={() => setQuantity(item.dish_id, 0)}><Trash2 size={15}/></button></div><div className="quantity"><button onClick={() => setQuantity(item.dish_id, item.quantity - 1)}><Minus size={13}/></button><span>{item.quantity}</span><button onClick={() => setQuantity(item.dish_id, item.quantity + 1)}><Plus size={13}/></button><b>₹{Number(item.line_total).toFixed(2)}</b></div>{item.allergens_known === false && <small className="unknown-allergen">Allergen details unavailable</small>}</div>)}</div><div className="budget-box"><div><span>YOUR BUDGET</span><b>₹{Number(cart.budget).toLocaleString('en-IN')}</b></div><div className="budget-track"><i style={{ width: `${Math.min(100, Number(cart.total) / Math.max(1, Number(cart.budget)) * 100)}%`, background: cart.within_budget ? '#66a47d' : '#d44538' }}/></div><small>{cart.within_budget ? `₹${(Number(cart.budget) - Number(cart.total)).toFixed(0)} left in your budget` : 'Over your current budget'}</small></div><div className="totals"><div><span>Subtotal</span><b>₹{Number(cart.subtotal).toFixed(2)}</b></div><div><span>Delivery</span><b>₹0.00</b></div><div className="total-line"><span>Total</span><b>₹{Number(cart.total).toFixed(2)}</b></div></div><button className="primary wide checkout" disabled={!cart.within_budget} onClick={prepare}>Review your order <ArrowRight size={17}/></button><div className="eta-note"><Clock3 size={14}/> {cart.eta?.minutes ? `~${cart.eta.minutes} min simulated delivery estimate` : 'Estimated delivery appears with your cart'}</div></> : <div className="cart-empty"><div>🧺</div><b>Your cart is waiting</b><p>Add something lovely from the menu and it’ll appear here.</p><button onClick={() => document.querySelector('.content-section')?.scrollIntoView({ behavior: 'smooth' })}>Browse dishes <ArrowRight size={14}/></button></div>}
      {createPortal(<><div className="rail-tabs" role="tablist"><button role="tab" aria-selected={!chatOpen} onClick={() => setChatOpen(false)}><ShoppingBag size={16}/> Cart ({cart?.items?.reduce((n, x) => n + x.quantity, 0) || 0})</button><button role="tab" aria-selected={chatOpen} onClick={() => setChatOpen(true)}><Bot size={16}/> Ask Genie</button></div><div className={`genie-panel ${chatOpen ? '' : 'closed'}`}><div className="chat-tools"><button type="button" onClick={clearChat} disabled={busy}>🗑 Clear chat</button>{voiceNote && <small role="status">{voiceNote}</small>}</div><div className="chat-messages" ref={el => { if (el) el.scrollTop = el.scrollHeight; }}>{messages.slice(-30).map((m, i) => <div className={`message ${m.role}`} key={i}><div className="message-icon">{m.role === 'assistant' ? <Sparkles size={13}/> : 'You'}</div><p style={{ whiteSpace: 'pre-wrap' }}>{m.text}</p>{m.role === 'assistant' ? <button type="button" className="speak-btn" aria-label={speaking === i ? 'Stop reading' : 'Read aloud'} onClick={() => toggleVoice(i, m.text)}>{speaking === i ? '⏹ Stop' : '🔊 Listen'}</button> : null}{m.tools?.length ? <small>{m.tools.map((t, k) => <span key={k}>{t.status === 'completed' ? '✓' : '✗'} {t.tool} </span>)}</small> : null}</div>)}{busy && <p><small>{step ? `Running ${step}…` : 'Genie is thinking…'}</small></p>}</div><div className="suggestions">{['Vegetarian under ₹300', 'No peanuts, please', 'My usual', new Date().getHours() < 11 ? 'idli under ₹200' : new Date().getHours() < 16 ? 'biryani under ₹300' : 'dosa under ₹300', 'Spicy veg under ₹300 in 45 minutes'].map(p => <button key={p} onClick={() => sendChat(p)}>{p}</button>)}</div><form className="chat-input" onSubmit={e => { e.preventDefault(); sendChat(); }}><input value={chatInput} onChange={e => setChatInput(e.target.value)} placeholder="Ask Genie anything…"/><button type="button" aria-label="Speak your order" onClick={listen}>{listening ? '🔴' : '🎤'}</button><button aria-label="Send message"><Send size={16}/></button></form><small className="consent-note"><ShieldCheck size={12}/> Genie always asks before placing an order.</small></div></>, document.body)}<p className="simulated-foot">*Delivery times are deterministic simulations, not live courier estimates.</p>
    </aside>
    {preview && <div className="modal-backdrop" role="presentation"><div className="preview-modal" role="dialog" aria-modal="true" aria-labelledby="preview-title"><button className="modal-close" onClick={() => setPreview(null)} aria-label="Close"><X/></button><span className="eyebrow"><ShieldCheck size={14}/> FINAL CHECK</span><h2 id="preview-title">Your order, your call.</h2><p className="muted">Please review this exact order. We’ll only place it when you confirm below.</p><div className="preview-restaurant">{preview.restaurant}</div>{preview.items.map((item: any) => <div className="preview-line" key={item.dish_id}><span>{item.quantity} × {item.name}</span><b>₹{Number(item.line_total).toFixed(2)}</b></div>)}<div className="preview-line"><span>Delivery fee</span><b>₹{Number(preview.delivery_fee).toFixed(2)}</b></div><div className="preview-total"><span>Total</span><b>₹{Number(preview.total).toFixed(2)}</b></div><div className="preview-alert"><ShieldCheck size={15}/> {preview.eta?.label || 'Simulated'} · ETA ~{preview.eta?.minutes || '—'} minutes. Allergen information is not medical advice.</div><div className="modal-actions"><button className="secondary" onClick={() => setPreview(null)}>Edit cart</button><button className="primary" onClick={confirmOrder}><Check size={16}/> Confirm & place order</button></div></div></div>}
    {profileOpen && <div className="modal-backdrop" role="presentation"><form className="preview-modal profile-modal" onSubmit={saveProfile}><button type="button" className="modal-close" onClick={() => setProfileOpen(false)} aria-label="Close"><X/></button><span className="eyebrow"><Leaf size={14}/> YOUR FOOD, YOUR WAY</span><h2>Food preferences</h2><p className="muted">We use these to filter options; missing allergen details are never assumed safe.</p><label>Diet<select name="diet" defaultValue={profile?.diet || 'veg'}><option value="veg">Vegetarian</option><option value="jain">Jain</option><option value="eggetarian">Eggetarian</option><option value="nonveg">Non-vegetarian</option><option value="vegan">Vegan</option></select></label><label>City<input name="city" defaultValue={profile?.city || ''} required/></label><label>Delivery address<input name="address" defaultValue={profile?.address || ''} placeholder="Street address or lat, lng"/></label><label>Allergies <small>(comma separated)</small><input name="allergens" defaultValue={profile?.allergens?.join(', ') || ''} placeholder="peanuts, dairy"/></label><label>Default budget (₹)<input name="budget" type="number" min="0" defaultValue={profile?.budget || 500}/></label><button className="primary wide">Save preferences <Check size={16}/></button></form></div>}
  </div>;
}
