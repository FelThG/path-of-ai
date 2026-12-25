-- PathOfAI extensions over Path of Building Community (PoE2) headless runtime.
-- Loaded after worker_init.lua + bridge.lua. Uses PoB2's own calcs, spec, itemsTab, and data tables.

local json = require("dkjson")
local common_base64 = require("base64")

local M = {}

local function num(v)
	return type(v) == "number" and v or 0
end

local function recalc_build()
	build.buildFlag = true
	runCallback("OnFrame")
	local env = build.calcsTab and build.calcsTab.mainEnv
	return env, env and env.player and env.player.output or {}
end

local TWO_DEC_METRICS = {
	Speed = true,
	CritMultiplier = true,
	EffectiveMovementSpeedMod = true,
	MovementSpeedWhileUsingSkill = true,
	EnergyShieldRechargeDelay = true,
	AreaOfEffectRadiusMetres = true,
	EnemyCritEffect = true,
}

local ONE_DEC_METRICS = {
	HitChance = true,
	CritChance = true,
	ManaPerSecondCost = true,
	ManaRegenRecovery = true,
	ManaLeechGainRate = true,
	NetManaSustain = true,
	EnergyShieldRegenRecovery = true,
	EnergyShieldRecharge = true,
	EnergyShieldLeechGainRate = true,
	NetESSustain = true,
	LifeRegenRecovery = true,
	LifeLeechGainRate = true,
	NetLifeSustain = true,
}

local function round_num(v, dec)
	if type(v) ~= "number" then return 0 end
	local mult = 10 ^ (dec or 0)
	if v >= 0 then
		return math.floor(v * mult + 0.5) / mult
	end
	return -math.floor(-v * mult + 0.5) / mult
end

local function round_metric(k, v)
	if TWO_DEC_METRICS[k] then return round_num(v, 2) end
	if ONE_DEC_METRICS[k] then return round_num(v, 1) end
	return round_num(v, 0)
end

local function collect_rich_metrics(out)
	out = out or (build.calcsTab and build.calcsTab.mainEnv and build.calcsTab.mainEnv.player and build.calcsTab.mainEnv.player.output) or {}
	local mana_regen = num(out.ManaRegenRecovery)
	local mana_cost_sec = num(out.ManaPerSecondCost)
	local mana_leech = num(out.ManaLeechGainRate)
	local es_regen = num(out.EnergyShieldRegenRecovery)
	local es_recharge = num(out.EnergyShieldRecharge)
	local es_cost_sec = num(out.ESPerSecondCost)
	local life_regen = num(out.LifeRegenRecovery)
	local life_cost_sec = num(out.LifePerSecondCost)
	local life_leech = num(out.LifeLeechGainRate)

	local raw_m = {
		-- Offence
		CombinedDPS = num(out.CombinedDPS),
		FullDPS = num(out.FullDPS),
		TotalDPS = num(out.TotalDPS),
		TotalDotDPS = num(out.TotalDotDPS),
		AverageDamage = num(out.AverageDamage),
		Speed = num(out.Speed),
		HitChance = num(out.HitChance),
		CritChance = num(out.CritChance),
		CritMultiplier = num(out.CritMultiplier),
		AreaOfEffectRadiusMetres = num(out.AreaOfEffectRadiusMetres),
		-- Pools & Spirit
		Life = num(out.Life),
		LifeUnreserved = num(out.LifeUnreserved),
		EnergyShield = num(out.EnergyShield),
		EnergyShieldRecoveryCap = num(out.EnergyShieldRecoveryCap),
		Mana = num(out.Mana),
		ManaUnreserved = num(out.ManaUnreserved),
		Spirit = num(out.Spirit),
		SpiritUnreserved = num(out.SpiritUnreserved),
		-- Comfort & Sustain
		EffectiveMovementSpeedMod = num(out.EffectiveMovementSpeedMod),
		MovementSpeedWhileUsingSkill = num(out.MovementSpeedWhileUsingSkill),
		ManaCost = num(out.ManaCost),
		ManaPerSecondCost = mana_cost_sec,
		ManaRegenRecovery = mana_regen,
		ManaLeechGainRate = mana_leech,
		NetManaSustain = mana_regen + mana_leech - mana_cost_sec,
		EnergyShieldRegenRecovery = es_regen,
		EnergyShieldRecharge = es_recharge,
		EnergyShieldRechargeDelay = num(out.EnergyShieldRechargeDelay),
		EnergyShieldLeechGainRate = num(out.EnergyShieldLeechGainRate),
		NetESSustain = es_regen + num(out.EnergyShieldLeechGainRate) - es_cost_sec,
		LifeRegenRecovery = life_regen,
		LifeLeechGainRate = life_leech,
		NetLifeSustain = life_regen + life_leech - life_cost_sec,
		-- Defence & Mitigation
		TotalEHP = num(out.TotalEHP),
		PhysicalMaximumHitTaken = num(out.PhysicalMaximumHitTaken),
		FireMaximumHitTaken = num(out.FireMaximumHitTaken),
		ColdMaximumHitTaken = num(out.ColdMaximumHitTaken),
		LightningMaximumHitTaken = num(out.LightningMaximumHitTaken),
		ChaosMaximumHitTaken = num(out.ChaosMaximumHitTaken),
		Armour = num(out.Armour),
		PhysicalDamageReduction = num(out.PhysicalDamageReduction),
		Evasion = num(out.Evasion),
		EvadeChance = num(out.EvadeChance),
		DeflectionRating = num(out.DeflectionRating),
		DeflectChance = num(out.DeflectChance),
		EffectiveBlockChance = num(out.EffectiveBlockChance),
		FireResist = num(out.FireResist),
		FireResistOverCap = num(out.FireResistOverCap),
		ColdResist = num(out.ColdResist),
		ColdResistOverCap = num(out.ColdResistOverCap),
		LightningResist = num(out.LightningResist),
		LightningResistOverCap = num(out.LightningResistOverCap),
		ChaosResist = num(out.ChaosResist),
		ChaosResistOverCap = num(out.ChaosResistOverCap),
		StunThreshold = num(out.StunThreshold),
		AilmentThreshold = num(out.AilmentThreshold),
		CritExtraDamageReduction = num(out.CritExtraDamageReduction),
		EnemyCritEffect = num(out.EnemyCritEffect),
		-- Attributes
		Str = num(out.Str),
		ReqStr = num(out.ReqStr),
		Dex = num(out.Dex),
		ReqDex = num(out.ReqDex),
		Int = num(out.Int),
		ReqInt = num(out.ReqInt),
	}
	local m = {}
	for k, v in pairs(raw_m) do
		m[k] = round_metric(k, v)
	end
	return m
end

local OPTIONAL_ZERO_METRICS = {
	FullDPS = true,
	TotalDotDPS = true,
	MovementSpeedWhileUsingSkill = true,
	ManaLeechGainRate = true,
	EnergyShieldRegenRecovery = true,
	EnergyShieldLeechGainRate = true,
	NetESSustain = true,
	LifeRegenRecovery = true,
	DeflectionRating = true,
	DeflectChance = true,
	EffectiveBlockChance = true,
	FireResistOverCap = true,
	ColdResistOverCap = true,
	LightningResistOverCap = true,
	ChaosResistOverCap = true,
	CritExtraDamageReduction = true,
}

local function compact_metrics_snapshot(m)
	local c = {}
	for k, v in pairs(m or {}) do
		if not (OPTIONAL_ZERO_METRICS[k] and v == 0) then
			if k == "LifeUnreserved" and v == m.Life then
			elseif k == "ManaUnreserved" and v == m.Mana then
			elseif k == "EnergyShieldRecoveryCap" and v == m.EnergyShield then
			elseif k == "TotalDPS" and v == m.CombinedDPS then
			else
				c[k] = v
			end
		end
	end
	return c
end

local function key_after_summary(m)
	return {
		CombinedDPS = m.CombinedDPS,
		TotalEHP = m.TotalEHP,
		Life = m.Life,
		EnergyShield = m.EnergyShield,
		Mana = m.Mana,
		Armour = m.Armour,
		Evasion = m.Evasion,
		Spirit = m.Spirit,
		SpiritUnreserved = m.SpiritUnreserved,
		FireResist = m.FireResist,
		ColdResist = m.ColdResist,
		LightningResist = m.LightningResist,
		ChaosResist = m.ChaosResist,
		NetManaSustain = m.NetManaSustain,
		Str = m.Str,
		ReqStr = m.ReqStr,
		Dex = m.Dex,
		ReqDex = m.ReqDex,
		Int = m.Int,
		ReqInt = m.ReqInt,
	}
end

local function metric_delta(after, before, compact_list)
	local d = {}
	for k, v in pairs(after) do
		local b = before[k] or 0
		if math.abs(v - b) > 1e-6 then
			d[k] = round_metric(k, v - b)
		end
	end
	if compact_list then
		if d.CombinedDPS then
			d.TotalDPS = nil
			d.AverageDamage = nil
			if math.abs(d.TotalDotDPS or 0) < math.abs(d.CombinedDPS) * 0.15 then
				d.TotalDotDPS = nil
			end
		end
		if d.Life and d.LifeUnreserved == d.Life then d.LifeUnreserved = nil end
		if d.Mana and d.ManaUnreserved == d.Mana then d.ManaUnreserved = nil end
		if d.EnergyShield and d.EnergyShieldRecoveryCap == d.EnergyShield then d.EnergyShieldRecoveryCap = nil end
		if not d.FireResist then d.FireResistOverCap = nil end
		if not d.ColdResist then d.ColdResistOverCap = nil end
		if not d.LightningResist then d.LightningResistOverCap = nil end
		if not d.ChaosResist then d.ChaosResistOverCap = nil end
	end
	return d
end

local function node_type_label(node)
	if node.type == "Keystone" then return "Keystone" end
	if node.type == "Notable" then return "Notable" end
	if node.type == "Socket" or node.containJewelSocket then return "Socket" end
	if node.type == "Mastery" then return "Mastery" end
	if node.ascendancyName then return "Ascendancy" end
	return node.type or "Normal"
end

local function matches_query(node, q_lower)
	if not q_lower or q_lower == "" then return true end
	if node.dn and node.dn:lower():find(q_lower, 1, true) then return true end
	for _, line in ipairs(node.sd or {}) do
		if line:lower():find(q_lower, 1, true) then
			return true
		end
	end
	return false
end

local function score_metrics(delta, sort_by, weights)
	if sort_by == "custom" and type(weights) == "table" then
		local s = 0
		for k, w in pairs(weights) do
			s = s + num(delta[k]) * num(w)
		end
		return s
	end
	if sort_by and sort_by ~= "" then
		return num(delta[sort_by])
	end
	return num(delta.CombinedDPS)
end

local function skill_groups_summary()
	local groups = {}
	local active_set = build.skillsTab.skillSets[build.skillsTab.activeSkillSet]
	local list = active_set and active_set.socketGroupList or build.skillsTab.socketGroupList or {}
	for idx, sg in ipairs(list) do
		local gems = {}
		for _, gem in ipairs(sg.gemList or {}) do
			gems[#gems + 1] = {
				name = gem.nameSpec or (gem.gemData and gem.gemData.name) or gem.skillId or "",
				level = gem.level,
				quality = gem.quality,
				enabled = gem.enabled ~= false,
				is_support = gem.gemData and gem.gemData.grantedEffect and gem.gemData.grantedEffect.support or false,
			}
		end
		groups[#groups + 1] = {
			index = idx,
			enabled = sg.enabled ~= false,
			includeInFullDPS = sg.includeInFullDPS == true,
			is_main = idx == build.mainSocketGroup,
			label = sg.label or "",
			slot = sg.slot or "",
			source = sg.source or "",
			gems = gems,
		}
	end
	return groups
end

local FIXED_CAMPAIGN_QUESTS = {
	{ key = "questAct 1ClearfellBeira", node_id = 34570, label = "Act 1 (Clearfell): Beira", reward = "+10% Cold Resistance", spirit = 0 },
	{ key = "questAct 1FreythornKing In The Mists", node_id = 46213, label = "Act 1 (Freythorn): King in the Mists", reward = "+30 Spirit", spirit = 30 },
	{ key = "questAct 1Ogham ManorCandlemass", node_id = 17386, label = "Act 1 (Ogham Manor): Candlemass", reward = "+20 Maximum Life", spirit = 0 },
	{ key = "questAct 2Spires of DesharSisters of Garukhan Shrine", node_id = 49308, label = "Act 2 (Spires of Deshar): Sisters of Garukhan", reward = "+10% Lightning Resistance", spirit = 0 },
	{ key = "questAct 3Azak BogIgnagduk", node_id = 14354, label = "Act 3 (Azak Bog): Ignagduk", reward = "+30 Spirit", spirit = 30 },
	{ key = "questAct 3Jiquani's MachinariumBlackjaw", node_id = 49123, label = "Act 3 (Jiquani's Machinarium): Blackjaw", reward = "+10% Fire Resistance", spirit = 0 },
	{ key = "questAct 4Eye of HinekoraSilent Hall", node_id = 9654, label = "Act 4 (Eye of Hinekora): Silent Hall", reward = "+5% Maximum Mana", spirit = 0 },
	{ key = "questInterlude 2Khari CrossingMolten Shrine", node_id = 48343, label = "Interlude 2 (Khari Crossing): Molten Shrine", reward = "+5% Maximum Life", spirit = 0 },
	{ key = "questInterlude 3Kriar VillageLythara", node_id = 55625, label = "Interlude 3 (Kriar Village): Lythara", reward = "+40 Spirit", spirit = 40 },
}

local TWO_HAND_BLOCKING_TYPES = {
	["talisman"] = "all",
	["quarterstaff"] = "all",
	["staff"] = "all",
	["crossbow"] = "all",
	["two hand sword"] = "all",
	["two hand axe"] = "all",
	["two hand mace"] = "all",
	["bow"] = "quiver_only",
}

local function get_weapon1_offhand_policy()
	local active_set = build.itemsTab and build.itemsTab.itemSets[build.itemsTab.activeItemSetId]
	local w1_slot = active_set and active_set["Weapon 1"]
	local w1 = w1_slot and w1_slot.selItemId and w1_slot.selItemId > 0 and build.itemsTab.items[w1_slot.selItemId] or nil
	if not w1 then
		return { is_two_handed = false, policy = "any", weapon1_type = nil, weapon1_base = nil }
	end
	local wtype = tostring(w1.type or (w1.base and w1.base.type) or ""):lower()
	local wbase = tostring(w1.baseName or ""):lower()
	for kw, pol in pairs(TWO_HAND_BLOCKING_TYPES) do
		if wtype == kw or wtype:find(kw, 1, true) or wbase:find(kw, 1, true) then
			return {
				is_two_handed = true,
				policy = pol,
				weapon1_type = w1.type or "",
				weapon1_base = w1.baseName or "",
			}
		end
	end
	return { is_two_handed = false, policy = "any", weapon1_type = w1.type or "", weapon1_base = w1.baseName or "" }
end

local function ensure_permanent_campaign_quests(auto_enable)
	local cfg_input = (build.configTab and build.configTab.input) or nil
	local spec = build.spec
	build._aiAutoQuests = build._aiAutoQuests or {}
	local cfg_changed = false
	local spec_changed = false
	if auto_enable ~= false and (tonumber(build.characterLevel) or 1) >= 65 then
		for _, q in ipairs(FIXED_CAMPAIGN_QUESTS) do
			if cfg_input and cfg_input[q.key] ~= true then
				cfg_input[q.key] = true
				build._aiAutoQuests[q.key] = true
				cfg_changed = true
			end
			-- PoB2 1.0+ moved permanent campaign rewards to detached isQuestReward passive nodes.
			local qnode = (spec and spec.nodes and q.node_id) and spec.nodes[q.node_id] or nil
			if qnode and not qnode.alloc and qnode.isQuestReward and qnode.isFreeAllocate and not qnode.isMultipleChoiceVariant then
				spec:AllocNode(qnode, { qnode })
				build._aiAutoQuests[q.key] = true
				spec_changed = true
			end
		end
	end
	if cfg_changed and build.configTab and build.configTab.BuildModList then
		build.configTab:BuildModList()
	end
	if spec_changed and spec and spec.BuildAllDependsAndPaths then
		spec:BuildAllDependsAndPaths()
	end
	return build._aiAutoQuests
end

local function get_standing_resists_no_charms(cur_metrics)
	local active_set = build.itemsTab and build.itemsTab.itemSets[build.itemsTab.activeItemSetId]
	if not active_set then
		return {
			FireResist = cur_metrics.FireResist,
			ColdResist = cur_metrics.ColdResist,
			LightningResist = cur_metrics.LightningResist,
			ChaosResist = cur_metrics.ChaosResist,
			active_charms_toggled = 0,
		}
	end
	local toggled = {}
	for _, cname in ipairs({ "Charm 1", "Charm 2", "Charm 3" }) do
		local cslot = active_set[cname]
		if type(cslot) == "table" and cslot.active and (cslot.selItemId or 0) > 0 then
			cslot.active = false
			local ui_c = build.itemsTab.slots and build.itemsTab.slots[cname]
			if ui_c and ui_c.active then
				ui_c.active = false
				toggled[#toggled + 1] = { slot = cslot, ui = ui_c }
			else
				toggled[#toggled + 1] = { slot = cslot }
			end
		end
	end
	if #toggled == 0 then
		return {
			FireResist = cur_metrics.FireResist,
			ColdResist = cur_metrics.ColdResist,
			LightningResist = cur_metrics.LightningResist,
			ChaosResist = cur_metrics.ChaosResist,
			active_charms_toggled = 0,
		}
	end
	if build.itemsTab.PopulateSlots then build.itemsTab:PopulateSlots() end
	local _, st_out = recalc_build()
	local res = {
		FireResist = round_num(num(st_out.FireResist), 0),
		ColdResist = round_num(num(st_out.ColdResist), 0),
		LightningResist = round_num(num(st_out.LightningResist), 0),
		ChaosResist = round_num(num(st_out.ChaosResist), 0),
		active_charms_toggled = #toggled,
	}
	for _, entry in ipairs(toggled) do
		entry.slot.active = true
		if entry.ui then entry.ui.active = true end
	end
	if build.itemsTab.PopulateSlots then build.itemsTab:PopulateSlots() end
	recalc_build()
	return res
end

function M.get_full_state(params)
	params = params or {}
	local compact = params.compact ~= false
	local auto_map = ensure_permanent_campaign_quests(params.auto_enable_campaign_quests ~= false)
	local env, out = recalc_build()
	local spec = build.spec
	local alloc_count = spec:CountAllocNodes()
	local used_tree, used_asc, ws1, ws2 = 0, 0, 0, 0
	for _, n in pairs(spec.allocNodes or {}) do
		if n.ascendancyName then
			used_asc = used_asc + 1
		elseif not n.isProxy and not n.isFreeAllocate and not n.isQuestReward then
			used_tree = used_tree + 1
		end
		if n.allocMode == 1 then
			ws1 = ws1 + 1
		elseif n.allocMode == 2 then
			ws2 = ws2 + 1
		end
	end
	for _ in pairs(spec.allocSubgraphNodes or {}) do
		used_tree = used_tree + 1
	end

	local gear = {}
	local active_set = build.itemsTab.itemSets[build.itemsTab.activeItemSetId]
	if active_set then
		for slot_name, slot in pairs(active_set) do
			if type(slot) == "table" and slot.selItemId and slot.selItemId > 0 then
				local item = build.itemsTab.items[slot.selItemId]
				if item then
					if compact then
						gear[#gear + 1] = {
							slot = slot_name,
							name = item.name,
							baseName = item.baseName,
							rarity = item.rarity,
							quality = item.quality or 0,
							corrupted = item.corrupted == true or nil,
						}
					else
						gear[#gear + 1] = {
							slot = slot_name,
							id = item.id,
							name = item.name,
							baseName = item.baseName,
							rarity = item.rarity,
							type = item.type,
							corrupted = item.corrupted == true,
						}
					end
				end
			end
		end
	end
	table.sort(gear, function(a, b) return a.slot < b.slot end)

	local cfg_input = (build.configTab and build.configTab.input) or {}
	local spirit_quest_list = {}
	local all_fixed_quests = {}
	local enabled_spirit, missing_spirit, auto_enabled_count = 0, 0, 0
	for _, q in ipairs(FIXED_CAMPAIGN_QUESTS) do
		local is_on = cfg_input[q.key] == true
		local was_auto = auto_map[q.key] == true
		if was_auto then auto_enabled_count = auto_enabled_count + 1 end
		local entry = {
			key = q.key,
			label = q.label,
			reward = q.reward,
			spirit = q.spirit,
			enabled = is_on,
			autoEnabled = was_auto,
		}
		all_fixed_quests[#all_fixed_quests + 1] = entry
		if q.spirit > 0 then
			if is_on then
				enabled_spirit = enabled_spirit + q.spirit
			else
				missing_spirit = missing_spirit + q.spirit
			end
			spirit_quest_list[#spirit_quest_list + 1] = entry
		end
	end
	local metrics = collect_rich_metrics(out)
	local standing_res = get_standing_resists_no_charms(metrics)
	local campaign_spirit = {
		expectedTotal = 100,
		enabledTotal = enabled_spirit,
		missingTotal = missing_spirit,
		autoEnabledCount = auto_enabled_count,
		effectiveSpirit = (metrics.Spirit or 0) + missing_spirit,
		effectiveSpiritUnreserved = (metrics.SpiritUnreserved or 0) + missing_spirit,
		quests = (not compact) and spirit_quest_list or nil,
		allFixedQuests = (not compact) and all_fixed_quests or nil,
	}
	local w1_policy = get_weapon1_offhand_policy()

	local skills_out
	if compact then
		skills_out = {}
		for _, sg in ipairs(skill_groups_summary()) do
			if sg.enabled then
				local gem_names = {}
				for _, g in ipairs(sg.gems or {}) do
					if g.enabled then
						gem_names[#gem_names + 1] = g.is_support and g.name or string.format("%s (%d/%d)", g.name, g.level or 1, g.quality or 0)
					end
				end
				if #gem_names > 0 then
					skills_out[#skills_out + 1] = {
						index = sg.index,
						is_main = sg.is_main or nil,
						gems = table.concat(gem_names, " + "),
					}
				end
			end
		end
	else
		skills_out = skill_groups_summary()
	end

	return {
		buildName = build.buildName or "",
		dbFileName = (not compact) and (build.dbFileName or "") or nil,
		level = build.characterLevel,
		className = spec.curClassName,
		ascendClassName = spec.curAscendClassName,
		treeVersion = spec.treeVersion,
		specTitle = spec.title or "Default",
		itemSetTitle = (active_set and active_set.title) or "Default",
		mainSocketGroup = build.mainSocketGroup,
		allocatedNodesCount = alloc_count,
		usedTreeNodesCount = used_tree,
		usedAscendancyNodesCount = used_asc,
		weaponSet1Count = ws1,
		weaponSet2Count = ws2,
		weapon1OffhandPolicy = w1_policy,
		metrics = compact and compact_metrics_snapshot(metrics) or metrics,
		standingResistsNoCharms = standing_res,
		campaignSpiritQuests = campaign_spirit,
		skills = skills_out,
		equipment = gear,
	}
end

function M.search_tree_nodes(params)
	params = params or {}
	local compact = params.compact ~= false
	local env, base_out = recalc_build()
	local baseline = collect_rich_metrics(base_out)
	local spec = build.spec
	local query = params.query and tostring(params.query):lower() or ""
	local max_depth = tonumber(params.max_depth or params.max_distance) or 10
	local max_eval = tonumber(params.max_evaluate) or 120
	local limit = tonumber(params.limit or params.top_n) or (compact and 10 or 25)
	local eval_mode = params.eval_mode == "single" and "single" or "path"
	local sort_by = params.sort_by or "CombinedDPS"
	local weights = params.weights
	local per_point = params.per_point ~= false
	local do_eval = params.evaluate ~= false

	local allowed_types = nil
	if type(params.node_types) == "table" and #params.node_types > 0 then
		allowed_types = {}
		for _, t in ipairs(params.node_types) do
			allowed_types[tostring(t)] = true
		end
	end

	local candidates = {}
	for node_id, node in pairs(spec.nodes) do
		if not node.alloc and node.modKey ~= "" and not env.grantedPassives[node_id] then
			local ntype = node_type_label(node)
			if allowed_types and not allowed_types[ntype] then
				goto next_node
			end
			-- Skip locked ascendancy unless explicitly requested
			if node.ascendancyName and not (allowed_types and allowed_types["Ascendancy"]) then
				goto next_node
			end
			local is_snipe = node.intuitiveLeapLikesAffecting and #node.intuitiveLeapLikesAffecting > 0
			local dist = is_snipe and 1 or (node.pathDist or 1000)
			if max_depth and dist > max_depth then
				goto next_node
			end
			if not matches_query(node, query) then
				goto next_node
			end
			if not is_snipe and eval_mode == "path" and (not node.path or #node.path == 0) then
				goto next_node
			end
			candidates[#candidates + 1] = {
				node = node,
				id = node_id,
				name = node.dn or "",
				type = ntype,
				dist = dist,
				is_snipe = is_snipe,
				stats = node.sd or {},
			}
		end
		::next_node::
	end

	table.sort(candidates, function(a, b)
		if a.dist ~= b.dist then return a.dist < b.dist end
		if a.type ~= b.type then return a.type < b.type end
		return a.id < b.id
	end)

	local results = {}
	local calcFunc = nil
	if do_eval then
		calcFunc = build.calcsTab:GetMiscCalculator()
	end

	local eval_count = 0
	for _, c in ipairs(candidates) do
		local entry = {
			id = c.id,
			name = c.name,
			type = c.type,
			point_cost = c.dist,
			stats = c.stats,
		}
		if do_eval and eval_count < max_eval then
			eval_count = eval_count + 1
			local override_nodes = {}
			local path_ids = {}
			if c.is_snipe or eval_mode ~= "path" or not c.node.path then
				override_nodes[c.node] = true
				path_ids = { c.id }
			else
				for _, pn in ipairs(c.node.path) do
					override_nodes[pn] = true
					if not pn.alloc then
						path_ids[#path_ids + 1] = pn.id
					end
				end
			end
			local out = calcFunc({ addNodes = override_nodes }, (baseline.FullDPS or 0) > 0)
			local after = collect_rich_metrics(out)
			local delta = metric_delta(after, baseline, compact)
			local raw_score = score_metrics(delta, sort_by, weights)
			local cost = math.max(1, #path_ids)
			if not compact or next(delta) ~= nil or raw_score ~= 0 then
				entry.point_cost = cost
				entry.path_node_ids = path_ids
				entry.delta = delta
				entry.score = round_num(per_point and (raw_score / cost) or raw_score, 1)
				entry.raw_score = round_num(raw_score, 1)
				results[#results + 1] = entry
			end
		elseif not do_eval then
			entry.score = -c.dist
			results[#results + 1] = entry
		end
	end

	table.sort(results, function(a, b)
		if (a.score or 0) ~= (b.score or 0) then
			return (a.score or 0) > (b.score or 0)
		end
		return (a.point_cost or 99) < (b.point_cost or 99)
	end)

	local trimmed = {}
	for i = 1, math.min(limit, #results) do
		local r = results[i]
		if compact then
			trimmed[i] = {
				id = r.id,
				name = r.name,
				type = r.type,
				point_cost = r.point_cost,
				is_snipe = r.is_snipe or nil,
				path_node_ids = r.path_node_ids,
				score = r.score,
				stats = r.stats,
				delta = r.delta,
			}
		else
			trimmed[i] = r
		end
	end

	if compact then
		return {
			compact = true,
			total_matching = #candidates,
			evaluated = eval_count,
			eval_mode = eval_mode,
			sort_by = sort_by,
			per_point = per_point,
			baseline_dps = baseline.CombinedDPS,
			baseline_ehp = baseline.TotalEHP,
			results = trimmed,
		}
	end

	return {
		total_matching = #candidates,
		evaluated = eval_count,
		eval_mode = eval_mode,
		sort_by = sort_by,
		per_point = per_point,
		baseline = baseline,
		results = trimmed,
	}
end

function M.audit_allocated_nodes(params)
	params = params or {}
	local compact = params.compact ~= false
	local env, base_out = recalc_build()
	local baseline = collect_rich_metrics(base_out)
	local spec = build.spec
	local sort_by = params.sort_by or "CombinedDPS"
	local weights = params.weights
	local max_refund = tonumber(params.max_refund_cost) or 6
	local limit = tonumber(params.limit or params.top_n) or (compact and 12 or 30)
	local calcFunc = build.calcsTab:GetMiscCalculator()

	local entries = {}
	for node_id, node in pairs(spec.allocNodes or {}) do
		if node.alloc and not node.isProxy and not node.isFreeAllocate and not node.isQuestReward and not node.ascendancyName and not env.grantedPassives[node_id] and node.modKey ~= "" then
			local dep_count = #(node.depends or {})
			if dep_count >= 1 and dep_count <= max_refund then
				local remove_map = {}
				local dep_ids = {}
				for _, dn in ipairs(node.depends) do
					remove_map[dn] = true
					dep_ids[#dep_ids + 1] = dn.id
				end
				local out = calcFunc({ removeNodes = remove_map }, (baseline.FullDPS or 0) > 0)
				local after = collect_rich_metrics(out)
				-- Loss caused by removing = baseline - after
				local loss = metric_delta(baseline, after, compact)
				local loss_score = score_metrics(loss, sort_by, weights)
				entries[#entries + 1] = {
					id = node_id,
					name = node.dn or "",
					type = node_type_label(node),
					alloc_mode = (node.allocMode and node.allocMode > 0) and node.allocMode or nil,
					refund_points = #dep_ids,
					depends_ids = (#dep_ids > 1 or not compact) and dep_ids or nil,
					stats = node.sd or {},
					loss_on_remove = loss,
					loss_per_point = round_num(loss_score / math.max(1, #dep_ids), 1),
				}
			end
		end
	end

	-- Lowest loss per point first (best candidates to refund!)
	table.sort(entries, function(a, b)
		return a.loss_per_point < b.loss_per_point
	end)

	local trimmed = {}
	for i = 1, math.min(limit, #entries) do
		trimmed[i] = entries[i]
	end
	if compact then
		return {
			compact = true,
			sort_by = sort_by,
			baseline_dps = baseline.CombinedDPS,
			baseline_ehp = baseline.TotalEHP,
			weakest_nodes = trimmed,
		}
	end
	return {
		baseline = baseline,
		sort_by = sort_by,
		weakest_nodes = trimmed,
	}
end

function M.scan_anoints(params)
	params = params or {}
	local compact = params.compact ~= false
	local env, base_out = recalc_build()
	local baseline = collect_rich_metrics(base_out)
	local spec = build.spec
	local query = params.query and tostring(params.query):lower() or ""
	local sort_by = params.sort_by or "CombinedDPS"
	local weights = params.weights
	local limit = tonumber(params.limit or params.top_n) or (compact and 10 or 25)
	local calcFunc = build.calcsTab:GetMiscCalculator()

	local results = {}
	for node_id, node in pairs(spec.nodes) do
		if node.type == "Notable" and not node.alloc and not node.ascendancyName and node.modKey ~= "" and matches_query(node, query) then
			local out = calcFunc({ addNodes = { [node] = true } }, (baseline.FullDPS or 0) > 0)
			local after = collect_rich_metrics(out)
			local delta = metric_delta(after, baseline, compact)
			local sc = score_metrics(delta, sort_by, weights)
			if not compact or query ~= "" or sc > 0 or next(delta) ~= nil then
				results[#results + 1] = {
					id = node_id,
					name = node.dn or "",
					stats = node.sd or {},
					recipes = node.recipes,
					delta = delta,
					score = round_num(sc, 1),
				}
			end
		end
	end

	table.sort(results, function(a, b)
		return a.score > b.score
	end)

	local trimmed = {}
	for i = 1, math.min(limit, #results) do
		trimmed[i] = results[i]
	end
	if compact then
		return {
			compact = true,
			scanned = #results,
			sort_by = sort_by,
			baseline_dps = baseline.CombinedDPS,
			baseline_ehp = baseline.TotalEHP,
			results = trimmed,
		}
	end
	return {
		scanned = #results,
		sort_by = sort_by,
		baseline = baseline,
		results = trimmed,
	}
end

function M.simulate_tree_mutation(params)
	local _, base_out = recalc_build()
	local baseline = collect_rich_metrics(base_out)
	local spec = build.spec
	local undo = spec:CreateUndoState()
	local commit = params.commit == true

	local removed_ids = {}
	local added_ids = {}

	local ok, err = pcall(function()
		for _, raw_id in ipairs(params.remove_node_ids or {}) do
			local nid = tonumber(raw_id)
			local node = nid and spec.nodes[nid]
			if node and node.alloc then
				spec:DeallocNode(node)
				removed_ids[#removed_ids + 1] = nid
			end
		end
		for _, raw_id in ipairs(params.add_node_ids or {}) do
			local nid = tonumber(raw_id)
			local node = nid and spec.nodes[nid]
			if node and not node.alloc then
				local is_snipe = node.intuitiveLeapLikesAffecting and #node.intuitiveLeapLikesAffecting > 0
				local path_nodes = is_snipe and { node } or (spec:GetAllocationPath(node, spec.allocMode or 0) or node.path)
				if path_nodes and #path_nodes > 0 then
					spec:AllocNode(node, path_nodes)
					added_ids[#added_ids + 1] = nid
					if node.type == "Keystone" or node.type == "Socket" or node.containJewelSocket then
						spec:BuildAllDependsAndPaths()
					end
				end
			end
		end
		spec:BuildAllDependsAndPaths()
	end)

	if not ok then
		spec:RestoreUndoState(undo)
		recalc_build()
		error({ code = "TREE_MUTATION_FAILED", message = tostring(err) })
	end

	local _, after_out = recalc_build()
	local after = collect_rich_metrics(after_out)
	local delta = metric_delta(after, baseline)

	local xml_text = nil
	local share_code = nil
	if params.include_export or commit then
		xml_text = build:SaveDB("ai-draft")
		if xml_text then
			share_code = common_base64.encode(Deflate(xml_text)):gsub("+", "-"):gsub("/", "_")
		end
	end

	local alloc_count = spec:CountAllocNodes()
	if not commit then
		spec:RestoreUndoState(undo)
		recalc_build()
	end

	if params.compact ~= false then
		return {
			compact = true,
			committed = commit,
			allocatedNodesCount = alloc_count,
			removed_ids = removed_ids,
			added_ids = added_ids,
			after_dps = after.CombinedDPS,
			after_ehp = after.TotalEHP,
			after_key = key_after_summary(after),
			delta = delta,
			share_code = params.include_export and share_code or nil,
			xml = params.include_xml and xml_text or nil,
		}
	end

	return {
		committed = commit,
		allocatedNodesCount = alloc_count,
		removed_ids = removed_ids,
		added_ids = added_ids,
		baseline = baseline,
		after = after,
		delta = delta,
		share_code = share_code,
		xml = params.include_xml and xml_text or nil,
	}
end

function M.export_build(params)
	recalc_build()
	local xml_text = build:SaveDB(params.name or "ai-draft")
	if not xml_text then
		error({ code = "EXPORT_FAILED", message = "SaveDB returned nil" })
	end
	local share_code = common_base64.encode(Deflate(xml_text)):gsub("+", "-"):gsub("/", "_")
	return {
		xml = xml_text,
		share_code = share_code,
	}
end

function M.query_craft_data(params)
	params = params or {}
	local compact = params.compact ~= false
	local kind = tostring(params.kind or "mods")
	local query = params.query and tostring(params.query):lower() or ""
	local tag_filter = params.tag and tostring(params.tag):lower() or nil
	local mod_type_filter = params.affix_type and tostring(params.affix_type):lower() or nil
	local limit = tonumber(params.limit or params.top_n) or (compact and 20 or 40)
	local results = {}

	if kind == "bases" then
		for base_id, base in pairs(data.itemBases or {}) do
			local bname = (base.name or base_id):lower()
			local btype = (base.type or ""):lower()
			local match_q = query == "" or bname:find(query, 1, true) or btype:find(query, 1, true)
			local match_t = not tag_filter or (base.tags and base.tags[tag_filter]) or btype == tag_filter
			if match_q and match_t then
				results[#results + 1] = {
					id = (not compact) and base_id or nil,
					name = base.name,
					type = base.type,
					socketLimit = base.socketLimit,
					implicit = base.implicit,
					req = base.req,
					weapon = base.weapon,
					armour = base.armour,
					tags = (not compact) and base.tags or nil,
				}
			end
		end
		table.sort(results, function(a, b) return (a.name or "") < (b.name or "") end)
	elseif kind == "runes" then
		for rune_id, rune in pairs(data.itemMods and data.itemMods.Runes or {}) do
			local slot_lines = {}
			if type(rune) == "table" and #rune > 0 then
				slot_lines = { unpack(rune) }
			elseif type(rune) == "table" then
				for sk, sv in pairs(rune) do
					if type(sv) == "table" and #sv > 0 then
						slot_lines[#slot_lines + 1] = tostring(sk) .. ": " .. table.concat(sv, "; ")
					end
				end
				table.sort(slot_lines)
			end
			local text = table.concat(slot_lines, " | ")
			if query == "" or rune_id:lower():find(query, 1, true) or text:lower():find(query, 1, true) then
				results[#results + 1] = {
					id = rune_id,
					type = rune.type,
					lines = slot_lines,
					weightKey = (not compact) and rune.weightKey or nil,
					modTags = (not compact) and rune.modTags or nil,
				}
			end
		end
		table.sort(results, function(a, b) return a.id < b.id end)
	else
		local table_name = params.pool or "Item"
		local mod_table = data.itemMods and data.itemMods[table_name] or {}
		local base_tags = nil
		if params.base_name and params.base_name ~= "" then
			local bname_lower = tostring(params.base_name):lower()
			for base_id, base in pairs(data.itemBases or {}) do
				if (base.name and base.name:lower() == bname_lower) or base_id:lower() == bname_lower then
					base_tags = base.tags
					break
				end
			end
		end
		local ilvl_max = params.ilvl and tonumber(params.ilvl) or nil
		for mod_id, mod in pairs(mod_table) do
			local lines = {}
			for i, l in ipairs(mod) do lines[i] = l end
			local text = table.concat(lines, " | ")
			local mtype = (mod.type or ""):lower()
			local match_q = query == "" or mod_id:lower():find(query, 1, true) or text:lower():find(query, 1, true) or (mod.group or ""):lower():find(query, 1, true)
			local match_type = not mod_type_filter or mtype == mod_type_filter
			local match_ilvl = not ilvl_max or ((mod.level or 0) <= ilvl_max)
			local spawn_weight = nil
			local match_tag = true
			if base_tags then
				match_tag = false
				for idx, wk in ipairs(mod.weightKey or {}) do
					if base_tags[wk] then
						spawn_weight = (mod.weightVal and mod.weightVal[idx]) or 0
						match_tag = spawn_weight > 0
						break
					end
				end
			elseif tag_filter then
				match_tag = false
				for idx, wk in ipairs(mod.weightKey or {}) do
					if wk:lower() == tag_filter and ((mod.weightVal and mod.weightVal[idx] or 1) > 0) then
						spawn_weight = mod.weightVal and mod.weightVal[idx]
						match_tag = true
						break
					end
				end
				if not match_tag then
					for _, mt in ipairs(mod.modTags or {}) do
						if mt:lower() == tag_filter then
							match_tag = true
							break
						end
					end
				end
			end
			if match_q and match_type and match_tag and match_ilvl then
				results[#results + 1] = {
					id = mod_id,
					type = mod.type,
					affix = mod.affix,
					group = mod.group,
					level = mod.level,
					spawn_weight = spawn_weight,
					lines = lines,
					weightKey = (not compact) and mod.weightKey or nil,
					weightVal = (not compact) and mod.weightVal or nil,
					modTags = mod.modTags,
				}
			end
		end
		table.sort(results, function(a, b)
			if (a.group or "") ~= (b.group or "") then return (a.group or "") < (b.group or "") end
			return (a.level or 0) < (b.level or 0)
		end)
	end

	local trimmed = {}
	for i = 1, math.min(limit, #results) do
		trimmed[i] = results[i]
	end
	return {
		kind = kind,
		total = #results,
		results = trimmed,
	}
end

function M.load_build_raw(params)
	local path = tostring(params.path or "")
	if path == "" then
		error({ code = "BUILD_NOT_FOUND", message = "path is required" })
	end
	local f, err = io.open(path, "r")
	if not f then
		error({ code = "BUILD_NOT_FOUND", message = "cannot open " .. path, details = { err = err } })
	end
	local xml = f:read("*a")
	f:close()
	loadBuildFromXML(xml, path)
	runCallback("OnFrame")
	recalc_build()
	return M.get_full_state()
end

local CATALYST_NAME_TO_ID = {
	["flesh"] = 1, ["life"] = 1,
	["neural"] = 2, ["mana"] = 2,
	["carapace"] = 3, ["defence"] = 3, ["defences"] = 3,
	["uul-netol's"] = 4, ["uul-netol"] = 4, ["physical"] = 4,
	["xoph's"] = 5, ["xoph"] = 5, ["fire"] = 5,
	["tul's"] = 6, ["tul"] = 6, ["cold"] = 6,
	["esh's"] = 7, ["esh"] = 7, ["lightning"] = 7,
	["chayula's"] = 8, ["chayula"] = 8, ["chaos"] = 8,
	["reaver"] = 9, ["attack"] = 9,
	["sibilant"] = 10, ["caster"] = 10,
	["skittering"] = 11, ["speed"] = 11,
	["adaptive"] = 12, ["attribute"] = 12, ["attributes"] = 12,
	["necrotic"] = 13, ["minion"] = 13,
}

local function infer_mod_tags_for_line(ln)
	local l = tostring(ln or ""):lower()
	local tags = {}
	local function add_t(t) tags[#tags + 1] = t end
	if l:find("life", 1, true) then add_t("life") end
	if l:find("mana", 1, true) then add_t("mana") end
	if l:find("armour", 1, true) or l:find("evasion", 1, true) or l:find("energy shield", 1, true) then add_t("defences") end
	if l:find("physical", 1, true) then add_t("physical") end
	if l:find("fire", 1, true) or l:find("all elemental resistances", 1, true) or l:find("elemental damage", 1, true) then add_t("fire") end
	if l:find("cold", 1, true) or l:find("all elemental resistances", 1, true) or l:find("elemental damage", 1, true) then add_t("cold") end
	if l:find("lightning", 1, true) or l:find("all elemental resistances", 1, true) or l:find("elemental damage", 1, true) then add_t("lightning") end
	if l:find("chaos", 1, true) then add_t("chaos") end
	if l:find("to attacks", 1, true) or l:find("attack speed", 1, true) or l:find("accuracy", 1, true) then add_t("attack") end
	if l:find("cast speed", 1, true) or l:find("spell", 1, true) then add_t("caster") end
	if l:find("speed", 1, true) then add_t("speed") end
	if l:find("strength", 1, true) or l:find("dexterity", 1, true) or l:find("intelligence", 1, true) or l:find("all attributes", 1, true) then add_t("attribute") end
	if l:find("minion", 1, true) then add_t("minion") end
	return tags
end

-- Declaratively patch an equipped slot item (Quality, Runes, Anoint, Catalyst, or Mod edits) without reading raw XML.
local function resolve_or_patch_item_text(item_set, slot_name, patch)
	local raw_txt = tostring(patch.item_text or "")
	local has_patches = (patch.quality ~= nil) or (patch.set_quality ~= nil) or (type(patch.runes) == "table")
		or (patch.anoint ~= nil) or (patch.catalyst ~= nil) or (type(patch.add_mods) == "table")
		or (type(patch.remove_mods_matching) == "table")

	if raw_txt ~= "" and not has_patches then
		return raw_txt
	end

	local base_raw = raw_txt
	if base_raw == "" then
		local slot = item_set and item_set[slot_name]
		local cur_id = slot and slot.selItemId or 0
		local cur_item = (cur_id and cur_id > 0) and build.itemsTab.items[cur_id] or nil
		if not cur_item then
			error({ code = "EMPTY_SLOT_FOR_PATCH", message = "Slot '" .. tostring(slot_name) .. "' has no equipped item to patch; provide item_text." })
		end
		base_raw = cur_item:BuildRaw()
	end

	local copy = new("Item"):Item(base_raw)
	if not copy or not copy.base then
		error({ code = "ITEM_PARSE_FAILED", message = "Could not parse base item for slot " .. tostring(slot_name) })
	end

	local q_val = patch.quality ~= nil and tonumber(patch.quality) or (patch.set_quality ~= nil and tonumber(patch.set_quality) or nil)
	if q_val ~= nil then
		copy.quality = q_val
	end

	if patch.sockets ~= nil then
		copy.itemSocketCount = tonumber(patch.sockets) or copy.itemSocketCount
	end

	if type(patch.runes) == "table" then
		if (copy.itemSocketCount or 0) < #patch.runes then
			copy.itemSocketCount = #patch.runes
		end
		copy.runes = {}
		for i = 1, copy.itemSocketCount do
			copy.runes[i] = patch.runes[i] or "None"
		end
		copy:UpdateRunes()
	end

	if patch.anoint ~= nil then
		local an_name = tostring(patch.anoint):gsub("^Allocates%s+", "")
		local kept = {}
		for _, ml in ipairs(copy.enchantModLines or {}) do
			if not tostring(ml.line or ""):match("^Allocates%s+") then
				kept[#kept + 1] = ml
			end
		end
		if an_name ~= "" then
			kept[#kept + 1] = { line = "Allocates " .. an_name, enchant = true, implicit = true }
		end
		copy.enchantModLines = kept
	end

	if patch.catalyst ~= nil then
		local cname = tostring(patch.catalyst):lower():gsub("%s*catalyst$", ""):gsub("^%s+", ""):gsub("%s+$", "")
		local cid = CATALYST_NAME_TO_ID[cname]
		if cid then
			copy.catalyst = cid
			copy.catalystQuality = tonumber(patch.catalyst_quality) or 20
			for _, ml in ipairs(copy.explicitModLines or {}) do
				if not ml.modTags or #ml.modTags == 0 then
					ml.modTags = infer_mod_tags_for_line(ml.line)
				end
			end
		end
	end

	if type(patch.remove_mods_matching) == "table" and #patch.remove_mods_matching > 0 then
		local kept = {}
		for _, ml in ipairs(copy.explicitModLines or {}) do
			local drop = false
			local ll = tostring(ml.line or ""):lower()
			for _, pat in ipairs(patch.remove_mods_matching) do
				if ll:find(tostring(pat):lower(), 1, true) then
					drop = true
					break
				end
			end
			if not drop then kept[#kept + 1] = ml end
		end
		copy.explicitModLines = kept
	end

	if type(patch.add_mods) == "table" then
		for _, ln in ipairs(patch.add_mods) do
			local clean = tostring(ln or "")
			if clean ~= "" then
				table.insert(copy.explicitModLines, {
					line = clean,
					crafted = true,
					modTags = infer_mod_tags_for_line(clean),
				})
			end
		end
	end

	return copy:BuildRaw()
end

function M.evaluate_custom_mods(params)
	params = params or {}
	local compact = params.compact ~= false
	local lines = params.mod_lines
	if type(lines) ~= "table" or #lines == 0 then
		error({ code = "INVALID_PARAMS", message = "mod_lines array is required" })
	end
	local _, base_out = recalc_build()
	local baseline = collect_rich_metrics(base_out)
	local cfg_set = build.configTab.configSets[build.configTab.activeConfigSetId]
	local custom_list = cfg_set.customModsList
	local saved_len = #custom_list
	local added_text = table.concat(lines, "\n")
	table.insert(custom_list, { title = "AI_Sandbox", enabled = true, text = added_text })
	build.configTab:BuildModList()
	local _, after_out = recalc_build()
	local after = collect_rich_metrics(after_out)
	local delta = metric_delta(after, baseline, false)

	local commit = params.commit == true
	if not commit then
		while #custom_list > saved_len do
			table.remove(custom_list)
		end
		build.configTab:BuildModList()
		recalc_build()
	end
	if compact then
		return {
			compact = true,
			committed = commit,
			mod_lines = lines,
			after_key = key_after_summary(after),
			delta = delta,
		}
	end
	return {
		committed = commit,
		mod_lines = lines,
		baseline = baseline,
		after = after,
		delta = delta,
	}
end

function M.evaluate_item_text(params)
	params = params or {}
	local compact = params.compact ~= false
	local slot_name = tostring(params.slot_name or params.slot or "")
	if slot_name == "" then
		error({ code = "INVALID_PARAMS", message = "slot_name (or slot) is required" })
	end
	local _, base_out = recalc_build()
	local baseline = collect_rich_metrics(base_out)

	local itemsTab = build.itemsTab
	local active_set = itemsTab.itemSets[itemsTab.activeItemSetId]
	local slot = active_set and active_set[slot_name]
	if not slot then
		error({ code = "INVALID_SLOT", message = "Unknown slot: " .. slot_name })
	end

	local item_text = resolve_or_patch_item_text(active_set, slot_name, params)
	if item_text == "" then
		error({ code = "INVALID_PARAMS", message = "Provide item_text or declarative patch fields (quality, runes, anoint, catalyst, add_mods)" })
	end

	local prev_item_id = slot.selItemId or 0
	local new_item = new("Item"):Item(item_text)
	if not new_item or not new_item.base then
		error({ code = "ITEM_PARSE_FAILED", message = "Could not parse item_text" })
	end

	-- Hard physical offhand compatibility check against 2-Handed Weapon 1
	if slot_name == "Weapon 2" then
		local w1_pol = get_weapon1_offhand_policy()
		local cand_type = tostring(new_item.type or (new_item.base and new_item.base.type) or ""):lower()
		if w1_pol.policy == "all" then
			error({
				code = "INCOMPATIBLE_OFFHAND_FOR_2H",
				message = "Cannot equip offhand (" .. tostring(new_item.type) .. ") in Weapon 2 while Weapon 1 is a Two-Handed weapon (" .. tostring(w1_pol.weapon1_base) .. ")",
			})
		elseif w1_pol.policy == "quiver_only" and not cand_type:find("quiver", 1, true) then
			error({
				code = "INCOMPATIBLE_OFFHAND_FOR_BOW",
				message = "Weapon 1 is a Bow; Weapon 2 only accepts a Quiver, not " .. tostring(new_item.type),
			})
		end
	end

	local ui_slot = itemsTab.slots and itemsTab.slots[slot_name] or nil
	local prev_ui_item_id = ui_slot and ui_slot.selItemId or prev_item_id
	new_item:NormaliseQuality()
	new_item:BuildModList()
	itemsTab:AddItem(new_item, true)
	slot.selItemId = new_item.id
	if ui_slot then
		if ui_slot.SetSelItemId then
			ui_slot:SetSelItemId(new_item.id)
		else
			ui_slot.selItemId = new_item.id
		end
	end
	itemsTab:PopulateSlots()
	itemsTab:AddUndoState()

	local _, after_out = recalc_build()
	local after = collect_rich_metrics(after_out)
	local delta = metric_delta(after, baseline, false)
	local equip_warnings = {}
	local preexisting_warnings = {}
	local equip_valid = true
	for _, pair in ipairs({ { "Str", "ReqStr" }, { "Dex", "ReqDex" }, { "Int", "ReqInt" } }) do
		local st, rq = pair[1], pair[2]
		local base_def = (baseline[rq] or 0) - (baseline[st] or 0)
		local after_def = (after[rq] or 0) - (after[st] or 0)
		if after_def > 0 then
			local msg = string.format("Missing %s (%d < %d)", st, after[st], after[rq])
			if base_def <= 0 or after_def > base_def then
				equip_warnings[#equip_warnings + 1] = msg
				equip_valid = false
			else
				preexisting_warnings[#preexisting_warnings + 1] = msg .. " (pre-existing)"
			end
		end
	end
	for _, r in ipairs({ "FireResist", "ColdResist", "LightningResist" }) do
		if (baseline[r] or 0) >= 75 and (after[r] or 0) < 75 then
			equip_warnings[#equip_warnings + 1] = string.format("%s uncapped (%d%%)", r, after[r] or 0)
		end
	end

	local commit = params.commit == true
	local share_code = nil
	if params.include_export then
		local xml_text = build:SaveDB("ai-draft")
		if xml_text then
			share_code = common_base64.encode(Deflate(xml_text)):gsub("+", "-"):gsub("/", "_")
		end
	end

	if not commit then
		slot.selItemId = prev_item_id
		if ui_slot then
			if ui_slot.SetSelItemId then
				ui_slot:SetSelItemId(prev_ui_item_id)
			else
				ui_slot.selItemId = prev_ui_item_id
			end
		end
		itemsTab:DeleteItem(new_item)
		itemsTab:PopulateSlots()
		recalc_build()
	end

	if compact then
		return {
			compact = true,
			committed = commit,
			equip_valid = equip_valid,
			equip_warnings = #equip_warnings > 0 and equip_warnings or nil,
			preexisting_warnings = #preexisting_warnings > 0 and preexisting_warnings or nil,
			slot_name = slot_name,
			item_name = new_item.name,
			base_name = new_item.baseName,
			type = new_item.type,
			after_key = key_after_summary(after),
			delta = delta,
			share_code = share_code,
		}
	end

	return {
		committed = commit,
		equip_valid = equip_valid,
		equip_warnings = equip_warnings,
		preexisting_warnings = preexisting_warnings,
		slot_name = slot_name,
		item_name = new_item.name,
		base_name = new_item.baseName,
		type = new_item.type,
		baseline = baseline,
		after = after,
		delta = delta,
		share_code = share_code,
	}
end

function M.list_uniques(params)
	params = params or {}
	local compact = params.compact ~= false
	local query = params.query and tostring(params.query):lower() or ""
	local type_filter = params.item_type and tostring(params.item_type):lower() or nil
	local limit = tonumber(params.limit or params.top_n) or (compact and 15 or 30)
	local results = {}
	for cat, list in pairs(data.uniques or {}) do
		if type(list) == "table" then
			for _, raw in ipairs(list) do
				local raw_l = tostring(raw):lower()
				local match_q = query == "" or raw_l:find(query, 1, true)
				if match_q then
					local item_name = raw:match("^[^\n]*\n([^\n]+)") or ""
					local base_line = raw:match("^[^\n]*\n[^\n]*\n([^\n]+)") or ""
					local base = data.itemBases[base_line]
					local itype = base and base.type and base.type:lower() or ""
					if not type_filter or itype == type_filter or cat:lower() == type_filter or base_line:lower():find(type_filter, 1, true) then
						if compact then
							local mods = {}
							local lnum = 0
							for ln in tostring(raw):gmatch("[^\r\n]+") do
								lnum = lnum + 1
								if lnum >= 3 and not ln:match("^Variant:") and not ln:match("^Implicits:") and not ln:match("^LevelReq:") and not ln:match("^Sockets:") then
									mods[#mods + 1] = ln:gsub("%b{}", "")
								end
							end
							results[#results + 1] = {
								name = item_name,
								base = base_line,
								type = base and base.type or cat,
								mods = mods,
							}
						else
							results[#results + 1] = {
								name = item_name,
								base = base_line,
								category = cat,
								type = base and base.type or "",
								raw = raw,
							}
						end
					end
				end
			end
		end
	end
	table.sort(results, function(a, b) return a.name < b.name end)
	local trimmed = {}
	for i = 1, math.min(limit, #results) do
		trimmed[i] = results[i]
	end
	return {
		total = #results,
		results = trimmed,
	}
end

function M.get_tree_graph()
	local tree = build.spec and build.spec.tree
	if not tree or not tree.nodes then
		error({ code = "NO_TREE", message = "No passive tree loaded" })
	end
	local nodes = {}
	local edges = {}
	local seen_edges = {}
	local minX, maxX, minY, maxY = 1e9, -1e9, 1e9, -1e9
	local active_asc = tostring(build.spec.curAscendClassName or "")

	for raw_id, n in pairs(tree.nodes) do
		local id = tonumber(raw_id)
		if id and n.x and n.y and not n.isProxy and n.type ~= "Mastery" then
			-- Include main tree + only the character's selected ascendancy cluster (matches PoE Ninja)
			if not n.ascendancyName or n.ascendancyName == active_asc then
				local kind = "N"
				if n.ascendancyName then
					kind = (n.type == "AscendClassStart") and "AS" or ((n.isNotable or n.type == "Notable") and "AN" or "A")
				elseif n.type == "ClassStart" then
					kind = "ST"
				elseif n.type == "Keystone" then
					kind = "KS"
				elseif n.type == "Notable" then
					kind = "NT"
				elseif n.type == "Socket" or n.containJewelSocket then
					kind = "S"
				end
				if n.x < minX then minX = n.x end
				if n.x > maxX then maxX = n.x end
				if n.y < minY then minY = n.y end
				if n.y > maxY then maxY = n.y end
				nodes[#nodes + 1] = {
					id = id,
					x = math.floor(n.x + 0.5),
					y = math.floor(n.y + 0.5),
					k = kind,
					dn = n.dn or "",
					sd = (kind ~= "ST" and kind ~= "AS" and n.sd and #n.sd > 0) and n.sd or nil,
				}
				for _, lid in ipairs(n.linkedId or {}) do
					local oid = tonumber(lid)
					local other = oid and tree.nodes[oid]
					if oid and other and other.x and other.y and not other.isProxy and other.type ~= "Mastery" then
						if (not other.ascendancyName or other.ascendancyName == active_asc) and (n.ascendancyName == other.ascendancyName) then
							if n.type ~= "ClassStart" and other.type ~= "ClassStart" then
								local a, b = id < oid and id or oid, id < oid and oid or id
								local ekey = a .. ":" .. b
								if not seen_edges[ekey] then
									seen_edges[ekey] = true
									edges[#edges + 1] = { a, b }
								end
							end
						end
					end
				end
			end
		end
	end
	table.sort(nodes, function(a, b) return a.id < b.id end)
	return {
		treeVersion = build.spec.treeVersion,
		ascendClassName = active_asc,
		bounds = { minX = minX, maxX = maxX, minY = minY, maxY = maxY },
		nodes = nodes,
		edges = edges,
	}
end

local function collect_main_skills_calc()
	local saved_main = build.mainSocketGroup
	local active_set = build.skillsTab.skillSets[build.skillsTab.activeSkillSet]
	local list = active_set and active_set.socketGroupList or build.skillsTab.socketGroupList or {}
	local out_skills = {}
	for idx, sg in ipairs(list) do
		if sg.enabled ~= false then
			local active_gem = nil
			for _, g in ipairs(sg.gemList or {}) do
				local is_sup = g.gemData and g.gemData.grantedEffect and g.gemData.grantedEffect.support or false
				if not is_sup and g.enabled ~= false then
					active_gem = g
					break
				end
			end
			if active_gem then
				build.mainSocketGroup = idx
				local senv, sout = recalc_build()
				local sk_out = (senv and senv.player and senv.player.mainSkill and senv.player.mainSkill.output) or sout
				local dps = num(sout.CombinedDPS)
				if dps > 0 or idx == saved_main then
					local mh = type(sk_out.MainHand) == "table" and sk_out.MainHand or (type(sout.MainHand) == "table" and sout.MainHand) or nil
					local dsrc = mh or sk_out
					local crit_w = math.min(1, math.max(0, num(dsrc.CritChance or sk_out.CritChance or sout.CritChance) / 100))
					local function elem_avg(dt)
						local ca = num(dsrc[dt .. "CritAverage"])
						local ha = num(dsrc[dt .. "HitAverage"])
						if ca > 0 or ha > 0 then
							return crit_w * ca + (1 - crit_w) * ha
						end
						return num(dsrc[dt .. "Average"]) + (num(dsrc[dt .. "Min"]) + num(dsrc[dt .. "Max"])) * 0.5
					end
					local p_hit = elem_avg("Physical")
					local f_hit = elem_avg("Fire")
					local c_hit = elem_avg("Cold")
					local l_hit = elem_avg("Lightning")
					local ch_hit = elem_avg("Chaos")
					local tot_hit = p_hit + f_hit + c_hit + l_hit + ch_hit
					local shares = { Physical = 0, Fire = 0, Cold = 0, Lightning = 0, Chaos = 0 }
					if tot_hit > 0 then
						shares.Physical = math.floor((p_hit / tot_hit) * 1000 + 0.5) / 10
						shares.Fire = math.floor((f_hit / tot_hit) * 1000 + 0.5) / 10
						shares.Cold = math.floor((c_hit / tot_hit) * 1000 + 0.5) / 10
						shares.Lightning = math.floor((l_hit / tot_hit) * 1000 + 0.5) / 10
						shares.Chaos = math.floor((ch_hit / tot_hit) * 1000 + 0.5) / 10
					end
					out_skills[#out_skills + 1] = {
						group_index = idx,
						is_main = (idx == saved_main),
						name = active_gem.nameSpec or (active_gem.gemData and active_gem.gemData.name) or sg.label or "Skill",
						level = active_gem.level or 1,
						quality = active_gem.quality or 0,
						links = #(sg.gemList or {}),
						dps = dps,
						speed = num(sout.Speed),
						crit_chance = num(sout.CritChance),
						crit_multi = num(sout.CritMultiplier),
						hit_chance = num(sout.HitChance),
						aoe_radius = num(sout.AreaOfEffectRadiusMetres),
						damage_shares = shares,
					}
				end
			end
		end
	end
	build.mainSocketGroup = saved_main
	recalc_build()
	table.sort(out_skills, function(a, b)
		if a.is_main ~= b.is_main then return a.is_main end
		return (a.dps or 0) > (b.dps or 0)
	end)
	local top = {}
	for i = 1, math.min(5, #out_skills) do top[i] = out_skills[i] end
	return top
end

function M.get_report_bundle(params)
	params = params or {}
	local full_params = {}
	for k, v in pairs(params) do full_params[k] = v end
	full_params.compact = false
	local state = M.get_full_state(full_params)
	-- Enrich equipment with full mod lines & sockets
	local rich_gear = {}
	local active_set = build.itemsTab.itemSets[build.itemsTab.activeItemSetId]
	local seen_item_ids = {}
	local function append_rich_item(slot_label, item)
		if not item then return end
		local function collect_lines(list)
			local out = {}
			for _, ml in ipairs(list or {}) do
				if ml.line and ml.line ~= "" then
					out[#out + 1] = ml.line
				end
			end
			return out
		end
		rich_gear[#rich_gear + 1] = {
			slot = slot_label,
			id = item.id,
			name = item.name,
			baseName = item.baseName,
			rarity = item.rarity,
			type = item.type,
			quality = item.quality or 0,
			corrupted = item.corrupted == true,
			sockets = item.sockets and #item.sockets or 0,
			runes = collect_lines(item.runeModLines),
			enchants = collect_lines(item.enchantModLines),
			implicits = collect_lines(item.implicitModLines),
			explicits = collect_lines(item.explicitModLines),
		}
	end
	if active_set then
		for slot_name, slot in pairs(active_set) do
			if type(slot) == "table" and slot.selItemId and slot.selItemId > 0 then
				local item = build.itemsTab.items[slot.selItemId]
				if item then
					seen_item_ids[tostring(slot_name)] = item.id
					append_rich_item(slot_name, item)
				end
			end
		end
	end
	for node_id, item_id in pairs(build.spec.jewels or {}) do
		if item_id and item_id > 0 and build.spec.allocNodes[node_id] then
			local j_item = build.itemsTab.items[item_id]
			if j_item then
				append_rich_item("Jewel Socket #" .. tostring(node_id), j_item)
			end
		end
	end
	table.sort(rich_gear, function(a, b) return a.slot < b.slot end)

	-- Active ConfigTab flags/numbers
	local active_cfg = {}
	local cfg_input = build.configTab and build.configTab.input or {}
	for k, v in pairs(cfg_input) do
		if v == true or (type(v) == "number" and v ~= 0) or (type(v) == "string" and v ~= "" and v ~= "None") then
			if not tostring(k):match("^quest") and not tostring(k):match("^enemy") then
				active_cfg[#active_cfg + 1] = { key = tostring(k), value = v }
			end
		end
	end
	table.sort(active_cfg, function(a, b) return a.key < b.key end)

	-- Allocated node IDs + Ascendancy notables + Keystones with full descriptions
	local keystones = {}
	local asc_and_ks = {}
	local alloc_ids = {}
	for raw_id, n in pairs(build.spec.allocNodes or {}) do
		local nid = tonumber(raw_id)
		if nid and not n.isProxy then
			alloc_ids[#alloc_ids + 1] = nid
		end
		if n.type == "Keystone" and n.dn then
			keystones[#keystones + 1] = n.dn
			asc_and_ks[#asc_and_ks + 1] = {
				id = nid or 0,
				name = n.dn,
				kind = "Keystone",
				ascendancyName = nil,
				icon = n.icon or "",
				stats = n.sd or {},
			}
		elseif n.ascendancyName and (n.isNotable or n.type == "Notable") and n.dn then
			asc_and_ks[#asc_and_ks + 1] = {
				id = nid or 0,
				name = n.dn,
				kind = "Ascendancy",
				ascendancyName = n.ascendancyName,
				icon = n.icon or "",
				stats = n.sd or {},
			}
		end
	end
	table.sort(alloc_ids)
	table.sort(keystones)
	table.sort(asc_and_ks, function(a, b)
		if a.kind ~= b.kind then return a.kind < b.kind end
		return a.name < b.name
	end)

	local exp = M.export_build({ name = params.name or "report" })
	state.equipment = rich_gear
	state.active_config = active_cfg
	state.keystones = keystones
	state.ascendancy_and_keystones = asc_and_ks
	state.allocated_node_ids = alloc_ids
	state.main_skills_calc = collect_main_skills_calc()
	state.share_code = exp.share_code
	if params.include_tree_graph then
		state.tree_graph = M.get_tree_graph()
	end
	return state
end

function M.save_workspace_draft(params)
	params = params or {}
	ensure_permanent_campaign_quests(true)
	local treeTab = build.treeTab
	local itemsTab = build.itemsTab
	local orig_spec_idx = treeTab.activeSpec or 1
	local orig_spec = treeTab.specList[orig_spec_idx]
	if not orig_spec.title or orig_spec.title == "" or orig_spec.title == "Default" then
		orig_spec.title = "Original"
	end
	local orig_item_set_id = itemsTab.activeItemSetId
	local orig_item_set = itemsTab.itemSets[orig_item_set_id]
	if orig_item_set and (not orig_item_set.title or orig_item_set.title == "" or orig_item_set.title == "Default") then
		orig_item_set.title = "Original"
	end

	-- Capture Tab 1 (Original) bundle first
	local tabs = {}
	local orig_bundle = M.get_report_bundle({ name = (params.name or "workspace") .. "_orig", include_tree_graph = false })
	orig_bundle.tab_id = "original"
	orig_bundle.tab_title = "Original"
	tabs[#tabs + 1] = orig_bundle

	for v_idx, v in ipairs(params.variants or {}) do
		local v_title = tostring(v.title or ("IA Variante " .. v_idx))
		-- Clone Original PassiveSpec into a new Spec tab
		local spec_xml = { elem = "Spec" }
		orig_spec:Save(spec_xml)
		local new_spec = new("PassiveSpec"):PassiveSpec(build, orig_spec.treeVersion)
		new_spec:Load(spec_xml, build.dbFileName)
		new_spec:PostLoad()
		new_spec.title = v_title
		table.insert(treeTab.specList, new_spec)
		local new_spec_idx = #treeTab.specList
		treeTab:SetActiveSpec(new_spec_idx)

		if v.reset_tree == true then
			new_spec:ResetNodes()
			new_spec:BuildAllDependsAndPaths()
		end
		for _, raw_id in ipairs(v.remove_node_ids or {}) do
			local nid = tonumber(raw_id)
			local node = nid and new_spec.nodes[nid]
			if node and node.alloc then
				new_spec:DeallocNode(node)
			end
		end
		for _, raw_id in ipairs(v.add_node_ids or {}) do
			local nid = tonumber(raw_id)
			local node = nid and new_spec.nodes[nid]
			if node and not node.alloc then
				local is_snipe = node.intuitiveLeapLikesAffecting and #node.intuitiveLeapLikesAffecting > 0
				local path_nodes = is_snipe and { node } or (new_spec:GetAllocationPath(node, new_spec.allocMode or 0) or node.path)
				if path_nodes and #path_nodes > 0 then
					new_spec:AllocNode(node, path_nodes)
					if node.type == "Keystone" or node.type == "Socket" or node.containJewelSocket then
						new_spec:BuildAllDependsAndPaths()
					end
				end
			end
		end
		new_spec:BuildAllDependsAndPaths()

		-- Optionally clone Original ItemSet if items are supplied for this variant
		local target_set_id = orig_item_set_id
		if type(v.items) == "table" and #v.items > 0 then
			local new_set = itemsTab:CopyItemSet(orig_item_set_id, v_title)
			target_set_id = new_set.id
			itemsTab:SetActiveItemSet(target_set_id)
			for _, it_entry in ipairs(v.items) do
				local s_name = tostring(it_entry.slot or it_entry.slot_name or "")
				local slot_obj = new_set[s_name]
				if slot_obj then
					local s_txt = resolve_or_patch_item_text(new_set, s_name, it_entry)
					if s_txt ~= "" then
						if s_name == "Weapon 2" then
							local pol = get_weapon1_offhand_policy()
							if pol.policy == "all" then
								error({ code = "INCOMPATIBLE_OFFHAND_FOR_2H", message = "Variant '" .. v_title .. "' tried to equip Weapon 2 with 2H Weapon 1 (" .. tostring(pol.weapon1_base) .. ")" })
							end
						end
						local parsed = new("Item"):Item(s_txt)
						if parsed and parsed.base then
							parsed:NormaliseQuality()
							parsed:BuildModList()
							itemsTab:AddItem(parsed, true)
							slot_obj.selItemId = parsed.id
							local ui_s = itemsTab.slots and itemsTab.slots[s_name]
							if ui_s then
								if ui_s.SetSelItemId then
									ui_s:SetSelItemId(parsed.id)
								else
									ui_s.selItemId = parsed.id
								end
							end
						end
					end
				end
			end
			itemsTab:PopulateSlots()
		else
			itemsTab:SetActiveItemSet(orig_item_set_id)
		end

		recalc_build()
		local v_bundle = M.get_report_bundle({ name = (params.name or "workspace") .. "_v" .. v_idx, include_tree_graph = false })
		v_bundle.tab_id = "variant_" .. v_idx
		v_bundle.tab_title = v_title
		v_bundle.spec_index = new_spec_idx
		v_bundle.item_set_id = target_set_id
		tabs[#tabs + 1] = v_bundle
	end

	-- Leave latest variant active by default (or Original if requested)
	if params.activate_original == true then
		treeTab:SetActiveSpec(orig_spec_idx)
		itemsTab:SetActiveItemSet(orig_item_set_id)
	end
	recalc_build()
	local exp = M.export_build({ name = params.name or "workspace" })
	return {
		xml = exp.xml,
		share_code = exp.share_code,
		tabs = tabs,
		tree_graph = M.get_tree_graph(),
	}
end

function M.analyze_build_in_lua(params)
	params = params or {}
	local top_n = tonumber(params.top_n) or 5
	local state = M.get_full_state({ compact = true })
	local m = state.metrics or {}

	-- Compact equipped gear with full mods/runes/anoints so LLM never needs read_file on .xml
	local compact_gear = {}
	local bonded_count = 0
	local active_set = build.itemsTab.itemSets[build.itemsTab.activeItemSetId]
	local function summarize_item(slot_label, item)
		if not item then return end
		local mods = {}
		for _, ml in ipairs(item.enchantModLines or {}) do
			if ml.line and ml.line ~= "" and not ml.rune then
				mods[#mods + 1] = "[enchant] " .. ml.line
			end
		end
		for _, ml in ipairs(item.implicitModLines or {}) do
			if ml.line and ml.line ~= "" then
				mods[#mods + 1] = "[imp] " .. ml.line
			end
		end
		for _, ml in ipairs(item.explicitModLines or {}) do
			if ml.line and ml.line ~= "" then
				mods[#mods + 1] = (ml.crafted and "[craft] " or (ml.desecrated and "[desec] " or "")) .. ml.line
			end
		end
		for _, ml in ipairs(item.runeModLines or {}) do
			if ml.bonded or tostring(ml.line or ""):match("^Bonded:") then
				bonded_count = bonded_count + 1
			end
		end
		local runes_names = {}
		for i = 1, (item.itemSocketCount or 0) do
			runes_names[i] = (item.runes and item.runes[i]) or "Empty"
		end
		compact_gear[#compact_gear + 1] = {
			slot = slot_label,
			name = item.name,
			base = item.baseName,
			rarity = item.rarity,
			q = item.quality or 0,
			corrupted = item.corrupted == true or nil,
			sockets = (item.itemSocketCount and item.itemSocketCount > 0) and item.itemSocketCount or nil,
			runes = #runes_names > 0 and runes_names or nil,
			catalyst = (item.catalyst and item.catalyst > 0) and string.format("#%d(%d%%)", item.catalyst, item.catalystQuality or 0) or nil,
			mods = mods,
		}
	end
	if active_set then
		for slot_name, slot in pairs(active_set) do
			if type(slot) == "table" and slot.selItemId and slot.selItemId > 0 and not slot_name:find("Swap", 1, true) and not slot_name:find("Set 3", 1, true) then
				summarize_item(slot_name, build.itemsTab.items[slot.selItemId])
			end
		end
	end
	for node_id, item_id in pairs(build.spec.jewels or {}) do
		if item_id and item_id > 0 and build.spec.allocNodes[node_id] then
			summarize_item("Jewel #" .. tostring(node_id), build.itemsTab.items[item_id])
		end
	end
	table.sort(compact_gear, function(a, b) return a.slot < b.slot end)

	-- Tree & Anoint quick scan in-memory (single pass, zero IPC overhead)
	local weak = M.audit_allocated_nodes({ sort_by = "CombinedDPS", max_refund_cost = 3, limit = top_n, compact = true }).weakest_nodes
	local top_dps = M.search_tree_nodes({ max_depth = 5, sort_by = "CombinedDPS", limit = top_n, compact = true }).results
	local top_ehp = M.search_tree_nodes({ max_depth = 5, sort_by = "TotalEHP", limit = math.min(4, top_n), compact = true }).results
	local top_anoints = M.scan_anoints({ sort_by = "CombinedDPS", limit = top_n, compact = true }).results

	-- Automatic gap-fix node lookup if any attribute or resistance is below target
	local gap_paths = {}
	if (m.Str or 0) < (m.ReqStr or 0) then
		gap_paths.Strength = M.search_tree_nodes({ query = "strength", max_depth = 4, sort_by = "Str", limit = 3, compact = true }).results
	end
	if (m.Dex or 0) < (m.ReqDex or 0) then
		gap_paths.Dexterity = M.search_tree_nodes({ query = "dexterity", max_depth = 4, sort_by = "Dex", limit = 3, compact = true }).results
	end
	if (m.Int or 0) < (m.ReqInt or 0) then
		gap_paths.Intelligence = M.search_tree_nodes({ query = "intelligence", max_depth = 4, sort_by = "Int", limit = 3, compact = true }).results
	end
	if (m.FireResist or 0) < 75 or (m.ColdResist or 0) < 75 or (m.LightningResist or 0) < 75 then
		gap_paths.ElementalResist = M.search_tree_nodes({ query = "elemental resistances", max_depth = 5, sort_by = "TotalEHP", limit = 3, compact = true }).results
	end

	return {
		state = state,
		gear = compact_gear,
		inactive_shaman_bonded_lines = (tostring(state.ascendClassName or "") ~= "Shaman" and bonded_count > 0) and bonded_count or nil,
		tree_opportunities = {
			weakest_allocated = weak,
			top_dps_paths = top_dps,
			top_ehp_paths = top_ehp,
			gap_fix_paths = next(gap_paths) ~= nil and gap_paths or nil,
			top_anoints = top_anoints,
		},
	}
end

function M.dispatch(req)
	local method = req.method
	local params = req.params or {}
	if method == "load_build_raw" then return M.load_build_raw(params) end
	if method == "get_full_state" then return M.get_full_state(params) end
	if method == "analyze_build_in_lua" then return M.analyze_build_in_lua(params) end
	if method == "get_tree_graph" then return M.get_tree_graph() end
	if method == "get_report_bundle" then return M.get_report_bundle(params) end
	if method == "save_workspace_draft" then return M.save_workspace_draft(params) end
	if method == "search_tree_nodes" then return M.search_tree_nodes(params) end
	if method == "audit_allocated_nodes" then return M.audit_allocated_nodes(params) end
	if method == "scan_anoints" then return M.scan_anoints(params) end
	if method == "simulate_tree_mutation" then return M.simulate_tree_mutation(params) end
	if method == "evaluate_custom_mods" then return M.evaluate_custom_mods(params) end
	if method == "evaluate_item_text" then return M.evaluate_item_text(params) end
	if method == "list_uniques" then return M.list_uniques(params) end
	if method == "export_build" then return M.export_build(params) end
	if method == "query_craft_data" then return M.query_craft_data(params) end
	error({ code = "UNKNOWN_METHOD", message = "Unknown AI extension method: " .. tostring(method) })
end

function poe2ai_dispatch(json_text)
	local req = json.decode(json_text)
	local ok, result = xpcall(function()
		return M.dispatch(req)
	end, function(err)
		if type(err) == "table" and err.code then return err end
		return { code = "AI_LUA_ERROR", message = tostring(err) }
	end)
	if ok then
		return json.encode({ id = req.id, ok = true, result = result })
	end
	return json.encode({ id = req.id, ok = false, error = result })
end

return M
