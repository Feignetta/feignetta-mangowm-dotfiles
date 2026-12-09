-- Dashboard layout ported from the GitS Neovim config, but wired to Victoria's
-- wallpaper-generated highlight groups so the art, quote and keys keep changing
-- with the theme. The art itself is Lain, saved in lua/dashboard/lain.txt.
local function art_items()
  local path = vim.fn.stdpath("config") .. "/lua/dashboard/lain.txt"
  local ok, lines = pcall(vim.fn.readfile, path)
  if not ok or #lines == 0 then
    return {}
  end
  -- The quote, the ten keys with gaps, and the startup line need about 24
  -- rows: give the art what is left, crop it from the bottom (the face
  -- stays), and drop it only when fewer than 14 rows remain.
  local avail = vim.o.lines - 24
  if avail < 14 then
    return {}
  end
  if avail < #lines then
    lines = vim.list_slice(lines, 1, avail)
  end
  local width = 0
  for _, line in ipairs(lines) do
    width = math.max(width, vim.fn.strdisplaywidth(line))
  end
  local items = {}
  for _, line in ipairs(lines) do
    line = line .. string.rep(" ", width - vim.fn.strdisplaywidth(line))
    local segs, i = {}, 1
    while i <= #line do
      local hl, len = "VictoriaArt", 1
      if line:sub(i, i + 2) == "//=" then
        hl, len = "VictoriaArtClip", 3
      else
        local ch = line:sub(i, i)
        if ch == "#" or ch == "%" then
          hl = "VictoriaArtHair"
        elseif ch == "@" then
          hl = "VictoriaArtEye"
        end
      end
      local last = segs[#segs]
      if last and last.hl == hl then
        last[1] = last[1] .. line:sub(i, i + len - 1)
      else
        segs[#segs + 1] = { line:sub(i, i + len - 1), hl = hl }
      end
      i = i + len
    end
    items[#items + 1] = { text = segs, align = "center" }
  end
  items[#items].padding = 1
  return items
end

-- Lain's line, in the slot the GitS dashboard used for its tagline box.
local function quote_items()
  local items = {
    {
      text = { { "If you're not remembered, then you never existed.", hl = "VictoriaFrameText" } },
      align = "center",
    },
  }
  items[#items].padding = 1
  return items
end

return {
  {
    "folke/snacks.nvim",
    opts = function(_, opts)
      opts.dashboard = opts.dashboard or {}
      opts.dashboard.width = 70
      opts.dashboard.sections = {
        art_items,
        quote_items,
        { section = "keys", gap = 1, padding = 1 },
        { section = "startup" },
      }
    end,
  },
}
