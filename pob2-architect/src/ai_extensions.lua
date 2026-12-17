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

	return {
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
end

local function metric_delta(after, before)
	local d = {}
	for k, v in pairs(after) do
		local b = before[k] or 0
		if math.abs(v - b) > 1e-6 then
			d[k] = v - b
		end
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
	{ key = "questAct 1ClearfellBeira", label = "Act 1 (Clearfell): Beira", reward = "+10% Cold Resistance", spirit = 0 },
	{ key = "questAct 1FreythornKing In The Mists", label = "Act 1 (Freythorn): King in the Mists", reward = "+30 Spirit", spirit = 30 },
	{ key = "questAct 1Ogham ManorCandlemass", label = "Act 1 (Ogham Manor): Candlemass", reward = "+20 Maximum Life", spirit = 0 },
	{ key = "questAct 2Spires of DesharSisters of Garukhan Shrine", label = "Act 2 (Spires of Deshar): Sisters of Garukhan", reward = "+10% Lightning Resistance", spirit = 0 },
	{ key = "questAct 3Azak BogIgnagduk", label = "Act 3 (Azak Bog): Ignagduk", reward = "+30 Spirit", spirit = 30 },
	{ key = "questAct 3Jiquani's MachinariumBlackjaw", label = "Act 3 (Jiquani's Machinarium): Blackjaw", reward = "+10% Fire Resistance", spirit = 0 },
	{ key = "questAct 4Eye of HinekoraSilent Hall", label = "Act 4 (Eye of Hinekora): Silent Hall", reward = "+5% Maximum Mana", spirit = 0 },
	{ key = "questInterlude 2Khari CrossingMolten Shrine", label = "Interlude 2 (Khari Crossing): Molten Shrine", reward = "+5% Maximum Life", spirit = 0 },
	{ key = "questInterlude 3Kriar VillageLythara", label = "Interlude 3 (Kriar Village): Lythara", reward = "+40 Spirit", spirit = 40 },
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
	if not cfg_input then return {} end
	build._aiAutoQuests = build._aiAutoQuests or {}
	local changed = false
	if auto_enable ~= false and (tonumber(build.characterLevel) or 1) >= 65 then
		for _, q in ipairs(FIXED_CAMPAIGN_QUESTS) do
			if cfg_input[q.key] ~= true then
				cfg_input[q.key] = true
				build._aiAutoQuests[q.key] = true
				changed = true
			end
		end
	end
	if changed and build.configTab and build.configTab.BuildModList then
		build.configTab:BuildModList()
	end
	return build._aiAutoQuests
end

function M.get_full_state(params)
	params = params or {}
	local auto_map = ensure_permanent_campaign_quests(params.auto_enable_campaign_quests ~= false)
	local env, out = recalc_build()
	local spec = build.spec
	local alloc_count = spec:CountAllocNodes()
	local used_tree, used_asc, ws1, ws2 = 0, 0, 0, 0
	for _, n in pairs(spec.allocNodes or {}) do
		if n.ascendancyName then
			used_asc = used_asc + 1
		elseif not n.isProxy then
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
	local campaign_spirit = {
		expectedTotal = 100,
		enabledTotal = enabled_spirit,
		missingTotal = missing_spirit,
		autoEnabledCount = auto_enabled_count,
		effectiveSpirit = (metrics.Spirit or 0) + missing_spirit,
		effectiveSpiritUnreserved = (metrics.SpiritUnreserved or 0) + missing_spirit,
		quests = spirit_quest_list,
		allFixedQuests = all_fixed_quests,
	}
	local w1_policy = get_weapon1_offhand_policy()

	return {
		buildName = build.buildName or "",
		dbFileName = build.dbFileName or "",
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
		metrics = metrics,
		campaignSpiritQuests = campaign_spirit,
		skills = skill_groups_summary(),
		equipment = gear,
	}
end

function M.search_tree_nodes(params)
	local env, base_out = recalc_build()
	local baseline = collect_rich_metrics(base_out)
	local spec = build.spec
	local query = params.query and tostring(params.query):lower() or ""
	local max_depth = params.max_depth ~= nil and tonumber(params.max_depth) or 10
	local max_eval = tonumber(params.max_evaluate) or 120
	local limit = tonumber(params.limit) or 25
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
			local delta = metric_delta(after, baseline)
			local raw_score = score_metrics(delta, sort_by, weights)
			local cost = math.max(1, #path_ids)
			entry.point_cost = cost
			entry.path_node_ids = path_ids
			entry.delta = delta
			entry.score = per_point and (raw_score / cost) or raw_score
			entry.raw_score = raw_score
			results[#results + 1] = entry
		elseif not do_eval then
			entry.score = -c.dist
			results[#results + 1] = entry
		end
	end

	table.sort(results, function(a, b)
		return (a.score or 0) > (b.score or 0)
	end)

	local compact = params.compact == true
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
	local env, base_out = recalc_build()
	local baseline = collect_rich_metrics(base_out)
	local spec = build.spec
	local sort_by = params.sort_by or "CombinedDPS"
	local weights = params.weights
	local max_refund = tonumber(params.max_refund_cost) or 6
	local limit = tonumber(params.limit) or 30
	local calcFunc = build.calcsTab:GetMiscCalculator()

	local entries = {}
	for node_id, node in pairs(spec.allocNodes or {}) do
		if node.alloc and not node.isProxy and not node.ascendancyName and not env.grantedPassives[node_id] and node.modKey ~= "" then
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
				local loss = metric_delta(baseline, after)
				local loss_score = score_metrics(loss, sort_by, weights)
				entries[#entries + 1] = {
					id = node_id,
					name = node.dn or "",
					type = node_type_label(node),
					alloc_mode = node.allocMode or 0,
					refund_points = #dep_ids,
					depends_ids = dep_ids,
					stats = node.sd or {},
					loss_on_remove = loss,
					loss_per_point = loss_score / math.max(1, #dep_ids),
				}
			end
		end
	end

	-- Lowest loss per point first (best candidates to refund!)
	table.sort(entries, function(a, b)
		return a.loss_per_point < b.loss_per_point
	end)

	local compact = params.compact == true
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
	local env, base_out = recalc_build()
	local baseline = collect_rich_metrics(base_out)
	local spec = build.spec
	local query = params.query and tostring(params.query):lower() or ""
	local sort_by = params.sort_by or "CombinedDPS"
	local weights = params.weights
	local limit = tonumber(params.limit) or 25
	local calcFunc = build.calcsTab:GetMiscCalculator()

	local results = {}
	for node_id, node in pairs(spec.nodes) do
		if node.type == "Notable" and not node.alloc and not node.ascendancyName and node.modKey ~= "" and matches_query(node, query) then
			local out = calcFunc({ addNodes = { [node] = true } }, (baseline.FullDPS or 0) > 0)
			local after = collect_rich_metrics(out)
			local delta = metric_delta(after, baseline)
			local sc = score_metrics(delta, sort_by, weights)
			results[#results + 1] = {
				id = node_id,
				name = node.dn or "",
				stats = node.sd or {},
				recipes = node.recipes,
				delta = delta,
				score = sc,
			}
		end
	end

	table.sort(results, function(a, b)
		return a.score > b.score
	end)

	local compact = params.compact == true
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

	if params.compact == true then
		return {
			compact = true,
			committed = commit,
			allocatedNodesCount = alloc_count,
			removed_ids = removed_ids,
			added_ids = added_ids,
			after_dps = after.CombinedDPS,
			after_ehp = after.TotalEHP,
			delta = delta,
			share_code = share_code,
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
	local kind = tostring(params.kind or "mods")
	local query = params.query and tostring(params.query):lower() or ""
	local tag_filter = params.tag and tostring(params.tag):lower() or nil
	local mod_type_filter = params.affix_type and tostring(params.affix_type):lower() or nil
	local limit = tonumber(params.limit) or 40
	local results = {}

	if kind == "bases" then
		for base_id, base in pairs(data.itemBases or {}) do
			local bname = (base.name or base_id):lower()
			local btype = (base.type or ""):lower()
			local match_q = query == "" or bname:find(query, 1, true) or btype:find(query, 1, true)
			local match_t = not tag_filter or (base.tags and base.tags[tag_filter]) or btype == tag_filter
			if match_q and match_t then
				results[#results + 1] = {
					id = base_id,
					name = base.name,
					type = base.type,
					socketLimit = base.socketLimit,
					implicit = base.implicit,
					req = base.req,
					weapon = base.weapon,
					armour = base.armour,
					tags = base.tags,
				}
			end
		end
		table.sort(results, function(a, b) return (a.name or "") < (b.name or "") end)
	elseif kind == "runes" then
		for rune_id, rune in pairs(data.itemMods and data.itemMods.Runes or {}) do
			local text = table.concat(rune, " | ")
			if query == "" or rune_id:lower():find(query, 1, true) or text:lower():find(query, 1, true) then
				results[#results + 1] = {
					id = rune_id,
					type = rune.type,
					lines = { unpack(rune) },
					weightKey = rune.weightKey,
					modTags = rune.modTags,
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
					weightKey = mod.weightKey,
					weightVal = mod.weightVal,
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

function M.evaluate_custom_mods(params)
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
	local delta = metric_delta(after, baseline)

	local commit = params.commit == true
	if not commit then
		while #custom_list > saved_len do
			table.remove(custom_list)
		end
		build.configTab:BuildModList()
		recalc_build()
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
	local item_text = tostring(params.item_text or "")
	local slot_name = tostring(params.slot_name or params.slot or "")
	if item_text == "" or slot_name == "" then
		error({ code = "INVALID_PARAMS", message = "item_text and slot_name are required" })
	end
	local _, base_out = recalc_build()
	local baseline = collect_rich_metrics(base_out)

	local itemsTab = build.itemsTab
	local active_set = itemsTab.itemSets[itemsTab.activeItemSetId]
	local slot = active_set and active_set[slot_name]
	if not slot then
		error({ code = "INVALID_SLOT", message = "Unknown slot: " .. slot_name })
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
	local delta = metric_delta(after, baseline)
	local equip_warnings = {}
	if after.Str < after.ReqStr then equip_warnings[#equip_warnings + 1] = string.format("Missing Str (%d < %d)", after.Str, after.ReqStr) end
	if after.Dex < after.ReqDex then equip_warnings[#equip_warnings + 1] = string.format("Missing Dex (%d < %d)", after.Dex, after.ReqDex) end
	if after.Int < after.ReqInt then equip_warnings[#equip_warnings + 1] = string.format("Missing Int (%d < %d)", after.Int, after.ReqInt) end
	for _, r in ipairs({ "FireResist", "ColdResist", "LightningResist" }) do
		if (baseline[r] or 0) >= 75 and (after[r] or 0) < 75 then
			equip_warnings[#equip_warnings + 1] = string.format("%s uncapped (%d%%)", r, after[r] or 0)
		end
	end
	local equip_valid = (after.Str >= after.ReqStr) and (after.Dex >= after.ReqDex) and (after.Int >= after.ReqInt)

	local commit = params.commit == true
	local share_code = nil
	if commit or params.include_export then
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

	return {
		committed = commit,
		equip_valid = equip_valid,
		equip_warnings = equip_warnings,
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
	local query = params.query and tostring(params.query):lower() or ""
	local type_filter = params.item_type and tostring(params.item_type):lower() or nil
	local limit = tonumber(params.limit) or 30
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
					sd = (kind ~= "N" and kind ~= "ST" and kind ~= "AS") and (n.sd or {}) or nil,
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
	local state = M.get_full_state(params)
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
				local s_name = tostring(it_entry.slot or "")
				local s_txt = tostring(it_entry.item_text or "")
				local slot_obj = new_set[s_name]
				if slot_obj and s_txt ~= "" then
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

function M.dispatch(req)
	local method = req.method
	local params = req.params or {}
	if method == "load_build_raw" then return M.load_build_raw(params) end
	if method == "get_full_state" then return M.get_full_state(params) end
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
