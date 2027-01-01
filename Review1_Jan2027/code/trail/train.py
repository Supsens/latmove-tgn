"""Self-supervised training and streaming scoring. Labels are never read here."""
import time
import numpy as np
import torch
import torch.nn.functional as F


def negatives(model, i, n, q, g):
    """Half uniform over hosts seen so far, half drawn from earlier events (popular hosts)."""
    half, dev = q // 2, model.dev
    hi = max(i, 1)
    pick = lambda col: col[torch.randint(0, hi, (n, q - half), generator=g, device=dev)].long()
    seen = torch.nonzero((model.out_h + model.in_h) > 0)[:, 0]
    if len(seen) < 2:
        seen = torch.arange(model.H, device=dev)
    uni = lambda: seen[torch.randint(0, len(seen), (n, half), generator=g, device=dev)]
    return torch.cat([uni(), pick(model._dst)], 1), torch.cat([uni(), pick(model._src)], 1)


def nce(logits, truth, neg):
    """Binary loss with false negatives (corruption equal to the truth) masked out."""
    w = (neg != truth[:, None]).float()
    return F.softplus(-logits[:, 0]) + (F.softplus(logits[:, 1:]) * w).sum(1) / w.sum(1).clamp(min=1)


def batch_loss(model, i, j, q, g, keep=None):
    nd, ns = negatives(model, i, j - i, q, g)
    la, ld, lc = model(i, j, nd, ns)
    loss = nce(ld, model._dst[i:j].long(), nd) + sum(lc)
    if la is not None:
        loss = loss + nce(la, model._src[i:j].long(), ns)
    s = model.surprise(la, ld, lc).detach()
    if keep is not None:
        k = keep(s)
        loss = loss[k] if k.any() else loss * 0
    return loss.mean(), s


def fit(model, stream, train_end, val_end, epochs=6, batch=2048, q=20, lr=2e-3, seed=0, log=print):
    """Train on events [0, train_end); keep the epoch with the lowest self-supervised loss on [train_end, val_end)."""
    torch.manual_seed(seed)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    total = epochs * (sum(1 for _ in stream.batches(0, train_end, batch)))
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, lr, total_steps=total + 1, pct_start=0.1)
    best, hist = (np.inf, None), []
    for ep in range(epochs):
        g = torch.Generator(device=model.dev).manual_seed(seed * 1000 + ep)
        model.train(); model.reset_state(); t0, acc, k = time.time(), 0.0, 0
        for i, j in stream.batches(0, train_end, batch):
            loss, _ = batch_loss(model, i, j, q, g)
            opt.zero_grad(set_to_none=True); loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step(); sched.step(); model.observe(i, j)
            acc += loss.detach(); k += 1
        model.eval(); va, vk = 0.0, 0
        g = torch.Generator(device=model.dev).manual_seed(12345)
        with torch.no_grad():
            for i, j in stream.batches(train_end, val_end, batch):
                l, _ = batch_loss(model, i, j, q, g)
                model.observe(i, j); va += l * (j - i); vk += j - i
        tr, va = float(acc) / max(k, 1), float(va) / max(vk, 1)
        hist.append(dict(epoch=ep, train=tr, val=va, seconds=round(time.time() - t0, 1)))
        log(f"epoch {ep}: train {tr:.4f}  val {va:.4f}  ({hist[-1]['seconds']} s)")
        if va < best[0]:
            best = (va, {k: v.detach().cpu().clone() for k, v in model.state_dict().items()})
    model.load_state_dict(best[1], strict=False)
    return hist


def score(model, stream, lo=0, hi=None, batch=2048, online_lr=0.0, online_from=None, q=20, seed=0, log=print, trim=0.999):
    """Replay the stream in time order. Every event is scored BEFORE it changes any state.

    online_lr > 0 keeps learning after `online_from` from already-scored events; the most surprising
    fraction (1 - trim) of each batch is left out of that update so that odd behaviour is not absorbed.
    """
    hi = hi or len(stream)
    online_from = hi if online_from is None or online_lr <= 0 else online_from
    opt = torch.optim.AdamW(model.parameters(), lr=online_lr, weight_decay=1e-4) if online_lr > 0 else None
    g = torch.Generator(device=model.dev).manual_seed(seed + 9)
    model.eval(); model.reset_state()
    out = torch.empty(hi - lo, 2 + len(model.cat_sizes), device="cpu")
    t0, mark = time.time(), 0

    def keep(s):
        r = s.argsort(0).argsort(0).float() / max(len(s) - 1, 1)
        return r.max(1).values <= trim

    for i, j in stream.batches(0, hi, batch):
        if i >= online_from:
            model.eval()
            loss, s = batch_loss(model, i, j, q, g, keep)
            opt.zero_grad(set_to_none=True); loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0); opt.step()
        else:
            with torch.no_grad():
                s = model.surprise(*model(i, j))
        model.observe(i, j)
        if j > lo:
            out[max(i, lo) - lo:j - lo] = s[max(lo - i, 0):].float().cpu()
        if j // 2_000_000 > mark:
            mark = j // 2_000_000
            log(f"  scored {j/1e6:.1f}M events, {j/(time.time()-t0):,.0f}/s")
    return out.numpy()
